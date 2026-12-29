import { API_BASE_URL } from "../api/client";

export type SnippetLanguage = "powershell" | "curl" | "python" | "typescript";

export const SNIPPET_LANGUAGES: { id: SnippetLanguage; label: string }[] = [
  { id: "powershell", label: "PowerShell" },
  { id: "curl", label: "cURL" },
  { id: "python", label: "Python" },
  { id: "typescript", label: "TypeScript" },
];

const MODEL = "anthropic/claude-haiku-4-5-20251001";
const BODY = `{"model":"${MODEL}","messages":[{"role":"user","content":"Hello!"}]}`;

/** A first request with this key, sent to the gateway this console is connected to. */
export function firstRequest(language: SnippetLanguage, key: string): string {
  switch (language) {
    case "powershell":
      return `Invoke-RestMethod \`
  -Uri "${API_BASE_URL}/v1/chat/completions" \`
  -Method POST \`
  -Headers @{ Authorization = "Bearer ${key}" } \`
  -ContentType "application/json" \`
  -Body '${BODY}'`;
    case "curl":
      return `curl ${API_BASE_URL}/v1/chat/completions \\
  -H "Authorization: Bearer ${key}" \\
  -H "Content-Type: application/json" \\
  -d '${BODY}'`;
    case "python":
      return `# pip install openai
from openai import OpenAI

client = OpenAI(
    api_key="${key}",
    base_url="${API_BASE_URL}/v1",
)

response = client.chat.completions.create(
    model="${MODEL}",
    messages=[{"role": "user", "content": "Hello!"}],
)
print(response.choices[0].message.content)`;
    case "typescript":
      return `// npm install openai
import OpenAI from "openai";

const client = new OpenAI({
  apiKey: "${key}",
  baseURL: "${API_BASE_URL}/v1",
});

const response = await client.chat.completions.create({
  model: "${MODEL}",
  messages: [{ role: "user", content: "Hello!" }],
});
console.log(response.choices[0].message.content);`;
  }
}
