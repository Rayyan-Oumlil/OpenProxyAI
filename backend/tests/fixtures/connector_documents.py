"""Small OpenAPI and WSDL documents for the connector tests."""

OPENAPI = """
openapi: 3.0.3
info: {title: Orders, version: "1"}
servers: [{url: "https://orders.example.com/v1"}]
components:
  schemas:
    Order:
      type: object
      properties:
        sku: {type: string}
        qty: {type: integer}
        parent: {$ref: "#/components/schemas/Order"}
  parameters:
    Id: {name: id, in: path, required: true, schema: {type: string}}
paths:
  /orders:
    get:
      operationId: listOrders
      summary: List orders
      parameters:
        - {name: status, in: query, schema: {type: string}}
        - {name: Authorization, in: header, schema: {type: string}}
        - {name: X-Trace, in: header, schema: {type: string}}
    post:
      operationId: createOrder
      requestBody:
        required: true
        content:
          application/json:
            schema: {$ref: "#/components/schemas/Order"}
  /orders/{id}:
    parameters: [{$ref: "#/components/parameters/Id"}]
    get: {summary: One order}
    delete: {operationId: "delete:order"}
  /upload:
    post:
      operationId: upload
      requestBody:
        required: true
        content:
          multipart/form-data:
            schema: {type: object}
"""

WSDL = """<?xml version="1.0" encoding="UTF-8"?>
<wsdl:definitions xmlns:wsdl="http://schemas.xmlsoap.org/wsdl/" xmlns:soap="http://schemas.xmlsoap.org/wsdl/soap/"
    xmlns:xsd="http://www.w3.org/2001/XMLSchema" xmlns:tns="urn:stock" targetNamespace="urn:stock">
  <wsdl:types>
    <xsd:schema targetNamespace="urn:stock" elementFormDefault="qualified">
      <xsd:element name="GetPrice">
        <xsd:complexType><xsd:sequence>
          <xsd:element name="symbol" type="xsd:string"/>
          <xsd:element name="count" type="xsd:int" minOccurs="0"/>
        </xsd:sequence></xsd:complexType>
      </xsd:element>
      <xsd:element name="GetPriceResponse" type="xsd:string"/>
    </xsd:schema>
  </wsdl:types>
  <wsdl:message name="GetPriceIn"><wsdl:part name="parameters" element="tns:GetPrice"/></wsdl:message>
  <wsdl:message name="GetPriceOut"><wsdl:part name="parameters" element="tns:GetPriceResponse"/></wsdl:message>
  <wsdl:portType name="StockPort">
    <wsdl:operation name="GetPrice">
      <wsdl:documentation>Latest price.</wsdl:documentation>
      <wsdl:input message="tns:GetPriceIn"/><wsdl:output message="tns:GetPriceOut"/>
    </wsdl:operation>
  </wsdl:portType>
  <wsdl:binding name="StockBinding" type="tns:StockPort">
    <soap:binding style="document" transport="http://schemas.xmlsoap.org/soap/http"/>
    <wsdl:operation name="GetPrice">
      <soap:operation soapAction="urn:stock#GetPrice"/>
      <wsdl:input><soap:body use="literal"/></wsdl:input>
    </wsdl:operation>
  </wsdl:binding>
  <wsdl:service name="Stock">
    <wsdl:port name="StockPort" binding="tns:StockBinding">
      <soap:address location="https://stock.example.com/soap"/>
    </wsdl:port>
  </wsdl:service>
</wsdl:definitions>
"""
