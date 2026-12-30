"""SAML sign-in for the admin console. Responses are really signed (xmlsec) by a test identity provider, so every
refusal here is the library and our checks refusing, not a mock. Requires DATABASE_URL."""

from __future__ import annotations

import base64
import datetime as dt
import uuid
import zlib
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse
from xml.etree import ElementTree

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from onelogin.saml2.utils import OneLogin_Saml2_Utils
from sqlalchemy import select, text

from app.config import settings
from app.database import SystemSessionLocal
from app.models.user import User
from tests.test_conversations_db import Api, member
from tests.test_mcp_pinning_db import _dispose_app_engines, pytestmark  # noqa: F401

CONNECTIONS = "/api/v1/sso/connections"
IDP, IDP_SSO = "https://idp.example.com/entity", "https://idp.example.com/sso"
BASE = settings.APP_BASE_URL.rstrip("/")


def key_pair() -> tuple[str, str]:
	key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
	name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "idp")])
	now = dt.datetime.now(dt.timezone.utc)
	cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
		.serial_number(x509.random_serial_number()).not_valid_before(now - dt.timedelta(days=1))
		.not_valid_after(now + dt.timedelta(days=30)).sign(key, hashes.SHA256()))
	pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
	return pem.decode(), cert.public_bytes(serialization.Encoding.PEM).decode()


KEY, CERT = key_pair()


def stamp(offset: int = 0) -> str:
	return (dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=offset)).strftime("%Y-%m-%dT%H:%M:%SZ")


def response(sp: SimpleNamespace, request_id: str, email: str, *, key=KEY, cert=CERT, audience=None, expires=300, sign=True, tamper=None) -> str:
	acs = f"{BASE}/api/v1/auth/saml/{sp.id}/acs"
	assertion = f"""<saml:Assertion xmlns:saml="urn:oasis:names:tc:SAML:2.0:assertion" ID="_a{uuid.uuid4().hex}" Version="2.0" IssueInstant="{stamp()}"><saml:Issuer>{IDP}</saml:Issuer><saml:Subject><saml:NameID Format="urn:oasis:names:tc:SAML:1.1:nameid-format:emailAddress">{email}</saml:NameID><saml:SubjectConfirmation Method="urn:oasis:names:tc:SAML:2.0:cm:bearer"><saml:SubjectConfirmationData InResponseTo="{request_id}" NotOnOrAfter="{stamp(expires)}" Recipient="{acs}"/></saml:SubjectConfirmation></saml:Subject><saml:Conditions NotBefore="{stamp(-600)}" NotOnOrAfter="{stamp(expires)}"><saml:AudienceRestriction><saml:Audience>{audience or sp.entity_id}</saml:Audience></saml:AudienceRestriction></saml:Conditions><saml:AuthnStatement AuthnInstant="{stamp()}" SessionIndex="_s1"><saml:AuthnContext><saml:AuthnContextClassRef>urn:oasis:names:tc:SAML:2.0:ac:classes:Password</saml:AuthnContextClassRef></saml:AuthnContext></saml:AuthnStatement></saml:Assertion>"""
	if sign:
		signed = OneLogin_Saml2_Utils.add_sign(assertion, key, cert, sign_algorithm="http://www.w3.org/2001/04/xmldsig-more#rsa-sha256", digest_algorithm="http://www.w3.org/2001/04/xmlenc#sha256")
		assertion = signed.decode() if isinstance(signed, bytes) else signed
		assertion = assertion.split("?>", 1)[-1] if assertion.startswith("<?xml") else assertion
	if tamper:
		assertion = assertion.replace(*tamper)
	xml = f"""<samlp:Response xmlns:samlp="urn:oasis:names:tc:SAML:2.0:protocol" xmlns:saml="urn:oasis:names:tc:SAML:2.0:assertion" ID="_r{uuid.uuid4().hex}" Version="2.0" IssueInstant="{stamp()}" Destination="{acs}" InResponseTo="{request_id}"><saml:Issuer>{IDP}</saml:Issuer><samlp:Status><samlp:StatusCode Value="urn:oasis:names:tc:SAML:2.0:status:Success"/></samlp:Status>{assertion}</samlp:Response>"""
	return base64.b64encode(xml.encode()).decode()


@pytest.fixture
async def sp(tenants):
	"""A SAML connection for org A, and a client signed in as its admin."""
	async with SystemSessionLocal() as session:
		await session.execute(text("UPDATE organizations SET plan = 'enterprise' WHERE id = :o"), {"o": tenants.a})
		await session.commit()
	admin = SimpleNamespace(id=tenants.user_a, email="a@test.local", role="admin")
	async with Api(tenants.a, admin, role="admin") as api:
		created = await api.http.post(CONNECTIONS, json={"protocol": "saml", "provider_name": "okta", "idp_entity_id": IDP, "idp_sso_url": IDP_SSO, "idp_x509_cert": CERT})
		assert created.status_code == 201, created.text
		identifier = created.json()["id"]
		yield SimpleNamespace(id=identifier, org=tenants.a, other=tenants.b, api=api, http=api.http, entity_id=f"{BASE}/api/v1/auth/saml/{identifier}/metadata")


async def begin(sp) -> tuple[str, str]:
	"""Start a sign-in: the request id the IdP would answer, and the RelayState it would echo."""
	sent = await sp.http.get(f"/api/v1/auth/saml/{sp.id}/login")
	assert sent.status_code == 302 and sent.headers["location"].startswith(IDP_SSO + "?"), sent.text
	query = parse_qs(urlparse(sent.headers["location"]).query)
	request = ElementTree.fromstring(zlib.decompress(base64.b64decode(query["SAMLRequest"][0]), -15))
	return request.get("ID"), query["RelayState"][0]


async def post(sp, saml_response: str, relay: str):
	return await sp.http.post(f"/api/v1/auth/saml/{sp.id}/acs", data={"SAMLResponse": saml_response, "RelayState": relay})


async def user_by(email):
	async with SystemSessionLocal() as session:
		return await session.scalar(select(User).where(User.email == email))


def new_email() -> str:
	return f"saml-{uuid.uuid4().hex[:8]}@example.com"


async def test_metadata_names_this_service_provider_and_its_consumer_url(sp):
	got = await sp.http.get(f"/api/v1/auth/saml/{sp.id}/metadata")
	assert got.status_code == 200 and sp.entity_id in got.text and f"{BASE}/api/v1/auth/saml/{sp.id}/acs" in got.text
	assert 'WantAssertionsSigned="true"' in got.text


async def test_a_signed_answer_signs_the_user_in_with_a_one_time_code(sp):
	request_id, relay = await begin(sp)
	email = new_email()
	done = await post(sp, response(sp, request_id, email), relay)
	assert done.status_code == 303, done.text
	code = parse_qs(urlparse(done.headers["location"]).query)["code"][0]
	tokens = await sp.http.post("/api/v1/auth/sso/exchange-code", json={"code": code})
	assert tokens.status_code == 200 and tokens.json()["access_token"]
	user = await user_by(email)
	assert str(user.org_id) == str(sp.org) and user.role == "developer" and str(user.sso_connection_id) == sp.id


@pytest.mark.parametrize("change", [
	{"sign": False},
	{"tamper": ("@example.com<", "@evil.example<")},
	{"key": "other"},
	{"audience": "https://someone-else.example"},
	{"expires": -900},
	{"request_id": "_not_the_one_we_sent"},
])
async def test_an_answer_that_is_not_exactly_right_signs_nobody_in(sp, change):
	change = dict(change)
	request_id, relay = await begin(sp)
	if change.get("key") == "other":
		change["key"], change["cert"] = key_pair()
	email = new_email()
	refused = await post(sp, response(sp, change.pop("request_id", request_id), email, **change), relay)
	assert refused.status_code == 400, refused.text
	assert await user_by(email) is None and await user_by(email.replace("@example.com", "@evil.example")) is None


async def test_an_answer_works_once(sp):
	request_id, relay = await begin(sp)
	answer = response(sp, request_id, new_email())
	assert (await post(sp, answer, relay)).status_code == 303
	assert (await post(sp, answer, relay)).status_code == 400


async def test_an_answer_nobody_asked_for_is_refused(sp):
	assert (await post(sp, response(sp, "_unsolicited", new_email()), "made-up")).status_code == 400


async def test_one_orgs_identity_provider_cannot_sign_in_another_orgs_user(sp):
	victim = await member(sp.other)
	request_id, relay = await begin(sp)
	refused = await post(sp, response(sp, request_id, victim.email), relay)
	assert refused.status_code == 403, refused.text


@pytest.mark.parametrize("body", [
	{"protocol": "saml", "provider_name": "x", "idp_entity_id": IDP, "idp_sso_url": IDP_SSO},
	{"protocol": "saml", "provider_name": "x", "idp_entity_id": IDP, "idp_sso_url": "http://idp.example.com/sso", "idp_x509_cert": CERT},
	{"protocol": "saml", "provider_name": "x", "idp_entity_id": IDP, "idp_sso_url": IDP_SSO, "idp_x509_cert": "not a certificate"},
	{"provider_name": "x"},
])
async def test_a_connection_missing_what_its_protocol_needs_is_refused(sp, body):
	assert (await sp.http.post(CONNECTIONS, json=body)).status_code == 422


async def test_the_oidc_routes_do_not_serve_a_saml_connection(sp):
	got = await sp.http.get("/api/v1/auth/sso/initiate", params={"connection_id": sp.id, "redirect_uri": f"{BASE}/api/v1/auth/sso/callback"})
	assert got.status_code == 404


async def test_a_deactivated_account_stays_out(sp):
	gone = await member(sp.org)
	async with SystemSessionLocal() as session:
		await session.execute(text("UPDATE users SET is_active = false WHERE id = :u"), {"u": gone.id})
		await session.commit()
	request_id, relay = await begin(sp)
	assert (await post(sp, response(sp, request_id, gone.email), relay)).status_code == 403
