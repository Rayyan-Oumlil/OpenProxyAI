import { API_BASE_URL } from "../../api/client";

const SNIPPET = `client = OpenAI(
  base_url="${API_BASE_URL}/v1",
  api_key="<your key>",
)`;

export function GatewaySnippet() {
  return <pre>{SNIPPET}</pre>;
}
