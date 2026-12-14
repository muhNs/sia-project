import { ChevronLeft, ChevronRight } from 'lucide-react';

interface CoAPaginationProps {
  page: number;
  pageSize: number;
  total: number;
  onPageChange: (page: number) => void;
}

export function CoAPagination({ page, pageSize, total, onPageChange }: CoAPaginationProps) {
  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  const first = total === 0 ? 0 : (page - 1) * pageSize + 1;
  const last = Math.min(page * pageSize, total);

  return (
    <div className="mt-4 flex items-center justify-between gap-3 text-[11px] text-[#303963]">
      <span>Menampilkan {first}–{last} dari {total} akun</span>
      <div className="flex items-center gap-1.5 [&_button]:grid [&_button]:h-[29px] [&_button]:min-w-[29px] [&_button]:place-items-center [&_button]:rounded-md [&_button]:border [&_button]:border-[#d9dff4] [&_button]:bg-white [&_button[aria-current=page]]:border-[#425bfa] [&_button[aria-current=page]]:bg-[#425bfa] [&_button[aria-current=page]]:text-white">
        <button className="cursor-pointer disabled:cursor-not-allowed disabled:opacity-45 focus-visible:outline-[3px] focus-visible:outline-[#a3b0ff] focus-visible:outline-offset-2" type="button" disabled={page <= 1} onClick={() => onPageChange(page - 1)} aria-label="Halaman sebelumnya">
          <ChevronLeft size={15} />
        </button>
        <span className="grid h-[29px] min-w-[29px] place-items-center rounded-md border border-[#425bfa] bg-[#425bfa] text-white">{page}</span>
        <button className="cursor-pointer disabled:cursor-not-allowed disabled:opacity-45 focus-visible:outline-[3px] focus-visible:outline-[#a3b0ff] focus-visible:outline-offset-2" type="button" disabled={page >= totalPages} onClick={() => onPageChange(page + 1)} aria-label="Halaman berikutnya">
          <ChevronRight size={15} />
        </button>
      </div>
    </div>
  );
}
