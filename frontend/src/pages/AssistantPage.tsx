import { useNavigate, useParams } from "react-router";
import { ChatView } from "../components/assistant/ChatView";
import { ConversationList } from "../components/assistant/ConversationList";
import { PageHeader } from "./PageHeader";

export default function AssistantPage() {
  const { conversationId } = useParams();
  const navigate = useNavigate();
  const id = conversationId ? Number(conversationId) : undefined;
  return (
    <>
      <PageHeader title="Assistant" description="Ask about your lectures. Answers come from your slides and link back to them." />
      <div className="grid gap-6 md:grid-cols-[16rem_1fr]">
        <ConversationList currentId={id} onDeleted={(gone) => gone === id && navigate("/assistant")} />
        <ChatView conversationId={id} />
      </div>
    </>
  );
}
