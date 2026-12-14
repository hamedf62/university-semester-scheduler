import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, DoorOpen, Filter, Plus, Search, Wrench } from "lucide-react";
import { api, type Faculty } from "../lib/api";
import { fa, fold } from "../lib/format";
import { useMe } from "../lib/roles";
import { ProjectPicker } from "../components/ProjectPicker";
import { RoomKindSelect } from "../components/RoomKindSelect";

const blank = { name: "", code: "", capacity: 30, type: "normal", building: "", faculty_id: null as number | null, is_active: true };
type Room = typeof blank & { id: number };

export function RoomsPage() {
  const me = useMe();
  const qc = useQueryClient();
  const [page, setPage] = useState(1);
  const [pid, setPid] = useState<number | null>(null);
  const [room, setRoom] = useState(blank);
  const [id, setId] = useState<number | null>(null);
  const [kindFilter, setKindFilter] = useState<string>("all");
  const [search, setSearch] = useState("");
  const [code, setCode] = useState("");
  const [label, setLabel] = useState("");

  const rooms = useQuery({ queryKey: ["classrooms", page], queryFn: () => api.list<Room>("classrooms", { page, size: 50 }) });
  const kinds = useQuery({ queryKey: ["room-kinds"], queryFn: api.roomKinds });
  const faculties = useQuery({ queryKey: ["faculties"], queryFn: () => api.list<Faculty>("faculties", { size: 50 }) });
  const states = useQuery({ queryKey: ["termRooms", pid], queryFn: () => api.termRooms(pid!), enabled: pid !== null });

  const save = useMutation({
    mutationFn: (work: () => Promise<unknown>) => work(),
    onSuccess: async () => {
      await Promise.all(
        ["classrooms", "room-kinds", "termRooms", "readiness", "progress", "precheck"].map((k) =>
          qc.invalidateQueries({ queryKey: [k] })
        )
      );
    }
  });

  const kindLabelMap = useMemo(() => {
    const map = new Map<string, string>();
    for (const k of kinds.data ?? []) map.set(k.code, k.label);
    return map;
  }, [kinds.data]);
  const facultyNameMap = useMemo(() => {
    const map = new Map<number, string>();
    for (const f of faculties.data?.items ?? []) map.set(f.id, f.name);
    return map;
  }, [faculties.data]);
  const stateById = useMemo(() => {
    const map = new Map<number, { in_term_active: boolean; note?: string }>();
    for (const s of states.data ?? []) map.set(s.id, s);
    return map;
  }, [states.data]);

  const kindLabel = (kCode: string) => kindLabelMap.get(kCode) ?? kCode;
  const facultyName = (fid: number | null | undefined) =>
    fid ? facultyNameMap.get(fid) ?? `دانشکده ${fid}` : "مشترک دانشگاه";

  const filteredRooms = useMemo(() => {
    const q = fold(search);
    return (rooms.data?.items ?? []).filter((r) => {
      if (kindFilter !== "all" && r.type !== kindFilter) return false;
      if (!q) return true;
      return fold(`${r.code} ${r.name} ${r.building}`).includes(q);
    });
  }, [rooms.data, kindFilter, search]);

  const kindCounts = useMemo(() => {
    const map = new Map<string, number>();
    for (const r of rooms.data?.items ?? []) {
      map.set(r.type, (map.get(r.type) ?? 0) + 1);
    }
    return map;
  }, [rooms.data]);

  return (
    <section className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold flex items-center gap-2">
            <DoorOpen className="w-6 h-6 text-primary" />
            <span>کلاس‌ها و ظرفیت</span>
          </h1>
          <p className="text-sm text-base-content/60">
            مدیریت فضاهای آموزشی، کارگاه‌ها، آزمایشگاه‌ها، سایت‌های کامپیوتر و سالن‌های ورزشی
          </p>
        </div>
        <ProjectPicker value={pid} onChange={setPid} />
      </div>

      {/* فرم ثبت / ویرایش کلاس */}
      <form
        className="card bg-base-100 shadow"
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate(async () => {
            if (id === null) await api.create("classrooms", room);
            else await api.update("classrooms", id, room);
            setRoom(blank);
            setId(null);
          });
        }}
      >
        <div className="card-body p-4 space-y-3">
          <div className="font-bold text-sm flex items-center gap-1.5">
            <Plus className="w-4 h-4 text-primary" />
            <span>{id === null ? "ثبت فضای جدید" : `ویرایش «${room.name}»`}</span>
          </div>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-6 items-end">
            <label className="form-control">
              <span className="label-text text-xs mb-1">کد</span>
              <input
                className="input input-bordered input-sm"
                required
                value={room.code}
                onChange={(e) => setRoom({ ...room, code: e.target.value })}
              />
            </label>
            <label className="form-control">
              <span className="label-text text-xs mb-1">نام کلاس</span>
              <input
                className="input input-bordered input-sm"
                required
                value={room.name}
                onChange={(e) => setRoom({ ...room, name: e.target.value })}
              />
            </label>
            <label className="form-control">
              <span className="label-text text-xs mb-1">ساختمان</span>
              <input
                className="input input-bordered input-sm"
                value={room.building}
                onChange={(e) => setRoom({ ...room, building: e.target.value })}
              />
            </label>
            <label className="form-control">
              <span className="label-text text-xs mb-1">ظرفیت</span>
              <input
                className="input input-bordered input-sm"
                type="number"
                required
                min={1}
                value={room.capacity || ""}
                onChange={(e) => setRoom({ ...room, capacity: Number(e.target.value) })}
              />
            </label>
            <div>
              <RoomKindSelect
                label="کاربری"
                value={room.type}
                onChange={(v) => setRoom({ ...room, type: v ?? "normal" })}
              />
            </div>
            <label className="form-control">
              <span className="label-text text-xs mb-1">دانشکده</span>
              <select
                className="select select-bordered select-sm"
                value={room.faculty_id ?? ""}
                onChange={(e) => setRoom({ ...room, faculty_id: e.target.value ? Number(e.target.value) : null })}
              >
                <option value="">مشترک دانشگاه</option>
                {(faculties.data?.items ?? []).map((f) => (
                  <option key={f.id} value={f.id}>{f.name}</option>
                ))}
              </select>
            </label>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
            <label className="label cursor-pointer gap-2 p-0">
              <input
                type="checkbox"
                className="checkbox checkbox-sm checkbox-primary"
                checked={room.is_active}
                onChange={(e) => setRoom({ ...room, is_active: e.target.checked })}
              />
              <span className="label-text text-sm">فعال در دانشگاه</span>
            </label>
            <div className="flex gap-2">
              {id !== null && (
                <button
                  type="button"
                  className="btn btn-sm btn-ghost"
                  onClick={() => { setRoom(blank); setId(null); }}
                >
                  انصراف
                </button>
              )}
              <button disabled={save.isPending} className="btn btn-primary btn-sm">
                {id === null ? "ثبت کلاس" : "ذخیره تغییرات"}
              </button>
            </div>
          </div>
        </div>
      </form>

      {[rooms.error, states.error, save.error].map((err, i) =>
        err ? <p role="alert" className="alert alert-error py-2 text-sm" key={i}>{err.message}</p> : null
      )}

      {/* فیلتر بر اساس ماهیت کلاس و جستجو */}
      <div className="card bg-base-100 shadow">
        <div className="card-body p-4 space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <Filter className="w-4 h-4 text-base-content/60" />
            <button
              type="button"
              className={`btn btn-xs ${kindFilter === "all" ? "btn-primary" : "btn-ghost"}`}
              onClick={() => setKindFilter("all")}
            >
              همه ({fa(rooms.data?.items.length ?? 0)})
            </button>
            {(kinds.data ?? []).filter((k) => k.is_active).map((k) => (
              <button
                type="button"
                key={k.code}
                className={`btn btn-xs ${kindFilter === k.code ? "btn-primary" : "btn-ghost"}`}
                onClick={() => setKindFilter(k.code)}
              >
                {k.label} ({fa(kindCounts.get(k.code) ?? 0)})
              </button>
            ))}
            <div className="flex-1" />
            <label className="input input-bordered input-sm flex items-center gap-2 w-60">
              <Search className="w-3.5 h-3.5 opacity-60" />
              <input
                type="text"
                className="grow"
                placeholder="جستجوی کد، نام یا ساختمان…"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </label>
          </div>

          <div className="overflow-x-auto">
            <table className="table table-zebra table-sm">
              <thead>
                <tr>
                  <th>کد</th>
                  <th>نام</th>
                  <th>ساختمان</th>
                  <th>ماهیت / کاربری</th>
                  <th>دانشکده</th>
                  <th>ظرفیت</th>
                  <th>وضعیت ترم</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {rooms.isLoading && (
                  <tr>
                    <td colSpan={8} className="py-8 text-center">
                      <span className="loading loading-spinner loading-sm text-primary" />
                    </td>
                  </tr>
                )}
                {filteredRooms.map((r) => {
                  const state = stateById.get(r.id);
                  return (
                    <tr key={r.id}>
                      <td className="font-mono text-xs">{r.code}</td>
                      <td className="font-medium">{r.name}</td>
                      <td className="text-xs text-base-content/70">
                        {r.building ? (
                          <span className="inline-flex items-center gap-1">
                            <Building2 className="w-3 h-3" /> {r.building}
                          </span>
                        ) : "—"}
                      </td>
                      <td>
                        <span className={`badge badge-sm ${r.type === "normal" ? "badge-ghost" : "badge-info badge-outline"}`}>
                          {kindLabel(r.type)}
                        </span>
                      </td>
                      <td className="text-xs">{facultyName(r.faculty_id)}</td>
                      <td>
                        <span className="badge badge-sm badge-outline">{fa(r.capacity)} نفر</span>
                      </td>
                      <td>
                        <label className="inline-flex items-center gap-1.5 cursor-pointer text-xs">
                          <input
                            type="checkbox"
                            className="checkbox checkbox-xs checkbox-success"
                            checked={!!state?.in_term_active && r.is_active}
                            disabled={!pid || !state || !r.is_active || save.isPending}
                            onChange={(e) => {
                              const active = e.target.checked;
                              save.mutate(() => api.setTermRoom(pid!, r.id, active, state?.note));
                            }}
                          />
                          <span>فعال در ترم انتخابی</span>
                        </label>
                      </td>
                      <td>
                        <button
                          type="button"
                          className="btn btn-xs btn-ghost"
                          onClick={() => { setRoom({ ...r }); setId(r.id); }}
                        >
                          ویرایش
                        </button>
                      </td>
                    </tr>
                  );
                })}
                {filteredRooms.length === 0 && (
                  <tr>
                    <td colSpan={8} className="text-center py-6 text-base-content/60">
                      فضایی با این فیلتر یافت نشد.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>

          <div className="flex items-center justify-center gap-2 pt-2">
            <button type="button" className="btn btn-xs" disabled={page <= 1} onClick={() => setPage(page - 1)}>
              قبلی
            </button>
            <span className="text-xs">{fa(page)}</span>
            <button
              type="button"
              className="btn btn-xs"
              disabled={page * 50 >= (rooms.data?.total ?? 0)}
              onClick={() => setPage(page + 1)}
            >
              بعدی
            </button>
          </div>
        </div>
      </div>

      {me?.role === "scheduler" && (
        <details className="collapse collapse-arrow bg-base-100 shadow">
          <summary className="collapse-title font-bold text-sm flex items-center gap-2">
            <Wrench className="w-4 h-4" />
            <span>تعریف و مدیریت ماهیت کلاس‌ها (کاربری فضا)</span>
          </summary>
          <div className="collapse-content space-y-3">
            <form
              className="flex flex-wrap gap-3 items-end"
              onSubmit={(e) => {
                e.preventDefault();
                save.mutate(async () => {
                  if (kinds.data?.some((k) => k.code === code)) await api.patchRoomKind(code, { label });
                  else await api.create("room-kinds", { code, label });
                  setCode("");
                  setLabel("");
                });
              }}
            >
              <label className="form-control">
                <span className="label-text text-xs mb-1">شناسهٔ ثابت</span>
                <input
                  className="input input-bordered input-sm font-mono"
                  required
                  pattern="[a-z][a-z0-9_]{0,63}"
                  value={code}
                  onChange={(e) => setCode(e.target.value)}
                />
              </label>
              <label className="form-control">
                <span className="label-text text-xs mb-1">عنوان</span>
                <input
                  className="input input-bordered input-sm"
                  required
                  value={label}
                  onChange={(e) => setLabel(e.target.value)}
                />
              </label>
              <button className="btn btn-primary btn-sm" disabled={save.isPending}>
                ذخیرهٔ کاربری
              </button>
            </form>
            <div className="flex flex-wrap gap-2">
              {kinds.data?.map((k) => (
                <div key={k.code} className="badge badge-lg gap-2 py-3">
                  <button
                    type="button"
                    className="link link-hover"
                    onClick={() => { setCode(k.code); setLabel(k.label); }}
                  >
                    {k.label} ({k.code})
                  </button>
                  <button
                    type="button"
                    className="btn btn-ghost btn-xs"
                    disabled={k.code === "normal" || save.isPending}
                    onClick={() => save.mutate(() => api.patchRoomKind(k.code, { is_active: !k.is_active }))}
                  >
                    {k.is_active ? "بایگانی" : "فعال‌سازی"}
                  </button>
                </div>
              ))}
            </div>
          </div>
        </details>
      )}
    </section>
  );
}
