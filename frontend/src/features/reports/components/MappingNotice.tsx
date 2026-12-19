import { Link } from 'react-router-dom';

export function MappingNotice({ count }: { count?: number }) {
  return <p role="status" className="rounded-xl border border-amber-100 bg-amber-50 p-4 text-sm text-amber-900">
    Pemetaan laporan belum lengkap{count ? ' · ' + count + ' akun belum dipetakan' : ''}.{' '}
    <Link className="font-semibold underline" to="/coa?report_group=BELUM_DIPETAKAN">Lihat akun di CoA</Link>
  </p>;
}
