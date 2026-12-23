import type { Metadata } from "next";

import { CallbackList } from "@/components/requests/callback-list";
import { RequestQueue } from "@/components/requests/request-queue";
import { TodoList } from "@/components/requests/todo-list";

export const metadata: Metadata = {
  title: "Richieste da gestire | prontoBadante",
};

export default function OperatoreRequestsPage() {
  return (
    <RequestQueue>
      <CallbackList />
      <TodoList />
    </RequestQueue>
  );
}
