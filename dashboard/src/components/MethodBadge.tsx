import type { Method } from "../api/types";

export default function MethodBadge({ method }: { method: Method }) {
  return <span className={`badge badge-${method}`}>{method}</span>;
}
