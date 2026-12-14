import { useQuery } from "@tanstack/react-query";
import { useEffect } from "react";
import { api } from "../lib/api";

/** انتخاب ترم؛ برنامه‌ریزی هر ترم جداگانه است. پیش‌فرض: جدیدترین ترم. */
export function ProjectPicker({
  value, onChange
}: { value: number | null; onChange: (id: number) => void }) {
  const projects = useQuery({ queryKey: ["projects"], queryFn: api.projects });
  useEffect(() => {
    if (value === null && projects.data?.length) {
      const active = projects.data.find((p) => p.is_active) ?? projects.data[0];
      onChange(active.id);
    }
  }, [value, projects.data, onChange]);
  return (
    <label className="flex items-center gap-2">
      <span className="text-sm">ترم</span>
      <select
        className="select select-bordered select-sm"
        value={value ?? ""}
        onChange={(e) => onChange(Number(e.target.value))}
      >
        {projects.data?.map((p) => (
          <option key={p.id} value={p.id}>{p.name}</option>
        ))}
      </select>
    </label>
  );
}
