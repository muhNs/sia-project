import {
  Building2,
  Files,
  Book,
  BookOpenCheck,
  FileSpreadsheet,
  LayoutDashboard,
  Network,
  Scale,
  Sparkles,
  TrendingUp,
  WalletCards,
  UsersRound,
} from "lucide-react";
import type { ChatSession, NavSectionConfig, PageId } from "@/types/navigation";

export const NAVIGATION_DATA: NavSectionConfig[] = [
  {
    title: "Data Umum",
    items: [
      {
        id: "dashboard",
        label: "Dashboard",
        icon: LayoutDashboard,
        href: "#",
      },
    ],
  },
  {
    title: "Master Data",
    items: [
      {
        id: "coa",
        label: "Kelola Akun (CoA)",
        icon: Network,
      },
    ],
  },
  {
    title: "Transaksi",
    items: [
      {
        id: "journals",
        label: "Jurnal Umum",
        icon: BookOpenCheck,
      },
      {
        id: "saldo-awal",
        label: "Saldo Awal",
        icon: WalletCards,
        href: "#",
      },
      {
        id: "ai-agent",
        label: "Asisten AI",
        icon: Sparkles,
        href: "#",
      },
    ],
  },
  {
    title: "Buku Besar",
    items: [
      {
        id: "ledger",
        label: "Buku Besar",
        icon: Book,
        href: "#",
      },
    ],
  },
  {
    title: "Laporan",
    items: [
      {
        id: "laporan",
        label: "Laporan",
        icon: FileSpreadsheet,
        hasDropdown: true,
        children: [
          {
            id: "neraca",
            label: "Neraca",
            icon: Scale,
            href: "#",
          },
          {
            id: "laba-rugi",
            label: "Laba Rugi",
            icon: TrendingUp,
            href: "#",
          },
        ],
      },
    ],
  },
  {
    title: "Pengaturan",
    items: [
      { id: "users", label: "Manajemen Pengguna", icon: UsersRound },
      { id: "branches", label: "Manajemen Cabang", icon: Building2 },
      { id: "journal-references", label: "Referensi Jurnal", icon: Files },
    ],
  },
];

export const CHAT_HISTORY_DATA: ChatSession[] = [
  {
    id: "1",
    title: "Input Beban Sewa Kantor",
    preview: "Tolong jurnal kas keluar 12jt...",
    timeGroup: "today",
    isActive: true,
  },
  {
    id: "2",
    title: "Ekstrak Invoice Client PT ABC",
    preview: "Lampiran invoice_termin_1.pdf",
    timeGroup: "today",
  },
  {
    id: "3",
    title: "Penyesuaian Akun Perlengkapan",
    preview: "Stok opname sisa 2.500.000...",
    timeGroup: "yesterday",
  },
  {
    id: "4",
    title: "Analisis Selisih Kas Kecil",
    preview: "Rekonsiliasi mutasi petty cash",
    timeGroup: "yesterday",
  },
  {
    id: "5",
    title: "Struktur CoA Perusahaan F&B",
    preview: "Rekomendasi akun HPP & Bahan Baku",
    timeGroup: "last7days",
  },
  {
    id: "6",
    title: "Perhitungan Depresiasi Kendaraan",
    preview: "Metode garis lurus 4 tahun",
    timeGroup: "last7days",
  },
];

export const PAGE_META: Record<PageId, { title: string; subtitle: string }> = {
  branches: { title: "Manajemen Cabang", subtitle: "" },
  "journal-references": { title: "Referensi Jurnal", subtitle: "" },
  users: {
    title: "Manajemen Pengguna",
    subtitle: "Kelola akun, role, dan status pengguna sistem",
  },
  coa: {
    title: "Kelola Akun (CoA)",
    subtitle: "Kelola daftar akun perusahaan",
  },
  journals: {
    title: "Jurnal Umum",
    subtitle: "Daftar dan pencarian jurnal transaksi",
  },
  "journal-create": {
    title: "Tambah Jurnal",
    subtitle: "Buat draft jurnal transaksi",
  },
  chat: {
    title: "Sistem Akuntansi & AI",
    subtitle: "Jakarta, Sabtu 31 Oktober 2026",
  },
  dashboard: {
    title: "Dashboard",
    subtitle: "Ringkasan performa keuangan perusahaan",
  },

  "saldo-awal": {
    title: "Saldo Awal",
    subtitle: "Kelola posisi awal akun dan posting jurnal pembukaan resmi",
  },
  "ai-agent": {
    title: "Asisten AI Akuntansi",
    subtitle: "Siapkan draf jurnal dari deskripsi transaksi.",
  },
  ledger: {
    title: "Buku Besar per Akun",
    subtitle: "Saldo awal, mutasi, dan saldo berjalan dari jurnal terposting",
  },
  neraca: {
    title: "Neraca",
    subtitle: "Posisi keuangan per 31 Oktober 2026",
  },
  "laba-rugi": {
    title: "Laba Rugi",
    subtitle: "Periode 1–31 Oktober 2026",
  },
  "arus-kas": {
    title: "Arus Kas",
    subtitle: "Periode 1–31 Oktober 2026 — metode tidak langsung",
  },
};

export const oneBranchPages = ["saldo-awal", "ledger", "neraca", "laba-rugi"];
export const scopePages = [
  "dashboard",
  "coa",
  "journals",
  "journal-references",
  ...oneBranchPages,
];

export const PAGE_ROUTES: Record<PageId, string> = {
  users: "/users",
  branches: "/branches",
  "journal-references": "/journal-references",
  coa: "/coa",
  journals: "/journals",
  "journal-create": "/journals/create",
  chat: "/",
  dashboard: "/dashboard",

  "saldo-awal": "/saldo-awal",
  "ai-agent": "/ai-agent",
  ledger: "/ledger",
  neraca: "/laporan/neraca",
  "laba-rugi": "/laporan/laba-rugi",
  "arus-kas": "/laporan/arus-kas",
};

export const getPageIdByPath = (pathname: string): PageId => {
  const matched = Object.entries(PAGE_ROUTES).find(
    ([, path]) => path === pathname,
  );
  return (matched?.[0] as PageId) ?? "chat";
};
