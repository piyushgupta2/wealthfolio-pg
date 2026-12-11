import { request } from "./workspace";

export type AssistantTopic = "net_worth" | "account_value";

interface Preview {
  version: string;
  topic: AssistantTopic;
  facts: Record<string, string | null>;
  localAnswer: string;
  model: string | null;
  fingerprint: string;
}

export const assistantApi = {
  preview: (topic: AssistantTopic) => request<Preview>(`/assistant/preview?topic=${topic}`),
  explain: ({ version, topic, fingerprint }: Preview) =>
    request<{ text: string }>("/assistant/explain", "POST", {
      version,
      topic,
      fingerprint,
      approved: true,
    }),
};
