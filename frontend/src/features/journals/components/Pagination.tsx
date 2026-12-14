import { ChevronLeft, ChevronRight } from 'lucide-react';

interface PaginationProps {
  page: number;
  pageSize: number;
  total: number;
  onPageChange: (page: number) => void;
}

export function Pagination({ page, pageSize, total, onPageChange }: PaginationProps) {
  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  const from = total === 0 ? 0 : (page - 1) * pageSize + 1;
  const to = Math.min(page * pageSize, total);

  return (
    <div className="mt-4 flex flex-wrap items-center justify-between gap-3 text-[11px] text-[#303963]">
      <span>Menampilkan {from}–{to} dari {total} jurnal</span>
      <nav aria-label="Paginasi jurnal" className="flex items-center gap-1.5 [&_button]:grid [&_button]:h-[29px] [&_button]:min-w-[29px] [&_button]:place-items-center [&_button]:rounded-md [&_button]:border [&_button]:border-[#d9dff4] [&_button]:bg-white [&_button[aria-current=page]]:border-[#425bfa] [&_button[aria-current=page]]:bg-[#425bfa] [&_button[aria-current=page]]:text-white">
        <button aria-label="Halaman sebelumnya" className="cursor-pointer disabled:cursor-not-allowed disabled:opacity-45 focus-visible:outline-[3px] focus-visible:outline-[#a3b0ff] focus-visible:outline-offset-2" type="button" disabled={page <= 1} onClick={() => onPageChange(page - 1)}>
          <ChevronLeft size={17} />
        </button>
        {Array.from({ length: Math.min(3, totalPages) }, (_, index) => Math.max(1, Math.min(page - 1, totalPages - 2)) + index).map(number => (
          <button key={number} type="button" aria-label={`Halaman ${number}`} className={`cursor-pointer disabled:cursor-not-allowed disabled:opacity-45 focus-visible:outline-[3px] focus-visible:outline-[#a3b0ff] focus-visible:outline-offset-2 ${number === page ? "grid h-[29px] min-w-[29px] place-items-center rounded-md border border-[#425bfa] bg-[#425bfa] text-white" : ''}`} aria-current={number === page ? 'page' : undefined} onClick={() => onPageChange(number)}>{number}</button>
        ))}
        <button aria-label="Halaman berikutnya" className="cursor-pointer disabled:cursor-not-allowed disabled:opacity-45 focus-visible:outline-[3px] focus-visible:outline-[#a3b0ff] focus-visible:outline-offset-2" type="button" disabled={page >= totalPages} onClick={() => onPageChange(page + 1)}>
          <ChevronRight size={17} />
        </button>
      </nav>
    </div>
  );
}
