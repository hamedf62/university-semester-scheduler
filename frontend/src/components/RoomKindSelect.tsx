import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";

export function RoomKindSelect({ label, value, inherit = false, onChange }: {
  label: string; value: string | null; inherit?: boolean; onChange: (value: string | null) => void;
}) {
  const kinds = useQuery({queryKey: ["room-kinds"], queryFn: api.roomKinds});
  return <label>{label}<select aria-label={label} className="select select-bordered" value={value ?? ""}
    disabled={!kinds.isSuccess} onChange={e => onChange(e.target.value || null)}>
    {inherit && <option value="">ارث‌بری از درس</option>}
    {(kinds.data ?? []).filter(k => k.is_active || k.code === value).map(k =>
      <option key={k.code} value={k.code} disabled={!k.is_active}>{k.label}</option>)}
  </select>{kinds.isError && <span role="alert">دریافت کاربری‌ها ناموفق بود.</span>}</label>;
}
