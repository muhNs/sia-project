import { useAuth } from "@/features/auth/authContext";
import { X } from "lucide-react";
import { NAVIGATION_DATA } from "@/constants/navigation";
import { NavItem } from "./NavItem";
import { UserProfileCard } from "./UserProfileCard";

interface LeftSidebarProps {
  open: boolean;
  onClose: () => void;
}

// Kelompok tampilan sidebar; ID dan tujuan route tetap mengikuti konfigurasi navigasi.
const groups = [
  { title: "Utama", ids: ["dashboard"] },
  { title: "Pengaturan", ids: ["users", "branches"] },
  { title: "Data Akuntansi", ids: ["coa", "saldo-awal"] },
  { title: "Transaksi", ids: ["journals", "ledger"] },
  { title: "Asisten Akuntansi", ids: ["ai-agent", "journal-references"] },
  { title: "Laporan", ids: ["laporan"] },
];
const items = NAVIGATION_DATA.flatMap((section) => section.items);
const groupedIds = new Set(groups.flatMap((group) => group.ids));
const otherItems = items.filter((item) => !groupedIds.has(item.id));

export const LeftSidebar = ({ open, onClose }: LeftSidebarProps) => {
  const { user } = useAuth();
  return (
    <aside
      id="left-navigation"
      className={`fixed inset-y-0 left-0 z-40 w-64 shrink-0 flex-col overflow-hidden border-r border-[#e6eaf2] bg-[#fcfdff] lg:static lg:flex ${open ? "flex shadow-xl lg:shadow-none" : "hidden"}`}
    >
      <div className="flex h-[86px] shrink-0 items-center justify-between border-b border-[#e6eaf2] px-5 lg:hidden">
        <div>
          <span className="text-xl font-bold tracking-tight text-[#10152f]">
            SIA
          </span>
          <p className="text-xs text-[#64708b]">Sistem Akuntansi</p>
        </div>
        <button
          onClick={onClose}
          aria-label="Tutup menu navigasi"
          className="grid size-10 place-items-center rounded-full text-[#485474] hover:bg-blue-50"
        >
          <X size={20} />
        </button>
      </div>
      <div className="custom-scrollbar flex-1 overflow-y-auto px-4 pt-6 pb-5">
        <div className="space-y-7">
          {groups.map((group) => (
            <div key={group.title}>
              <p className="mb-2 px-3 text-[11px] font-semibold uppercase tracking-wide text-[#78829c]">
                {group.title}
              </p>
              <nav className="space-y-1" aria-label={group.title}>
                {group.ids
                  .map((id) => items.find((item) => item.id === id))
                  .filter(
                    (item) =>
                      item !== undefined &&
                      (item.id !== "users" || user?.role === "ADMIN") &&
                      (item.id !== "ai-agent" || user?.role === "ACCOUNTANT"),
                  )
                  .map((item) => (
                    <NavItem
                      key={item.id}
                      item={
                        item.id === "branches" && user?.role === "ACCOUNTANT"
                          ? { ...item, label: "Cabang Saya" }
                          : item
                      }
                    />
                  ))}
              </nav>
            </div>
          ))}
          {otherItems.length > 0 && (
            <nav className="space-y-1" aria-label="Menu lainnya">
              {otherItems.map((item) => (
                <NavItem key={item.id} item={item} />
              ))}
            </nav>
          )}
        </div>
      </div>
      <div className="shrink-0 p-3">
        <UserProfileCard name={user?.name} role={user?.role} />
      </div>
    </aside>
  );
};
