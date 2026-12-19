import type { User } from '../types/user.types';
import { Modal } from '@/components/ui/Modal';

interface Props {
  user: User | null;
  error?: string | null;
  isSubmitting: boolean;
  onClose: () => void;
  onConfirm: () => Promise<void>;
}

export function ConfirmUserStatusDialog({ user, error, isSubmitting, onClose, onConfirm }: Props) {
  if (!user) return null;

  const willDeactivate = user.status === 'ACTIVE';

  return (
    <Modal
      open
      dismissible={!isSubmitting}
      onClose={onClose}
      title={willDeactivate ? 'Nonaktifkan pengguna?' : 'Aktifkan pengguna?'}
      maxWidthClass="sm:max-w-md"
      footer={
        <div className="flex justify-end gap-3">
          <button
            type="button"
            disabled={isSubmitting}
            onClick={onClose}
            className="h-10 rounded-lg border border-slate-200 px-4 text-sm font-semibold text-slate-700 hover:bg-slate-50"
          >
            Batal
          </button>
          <button
            type="button"
            disabled={isSubmitting}
            onClick={() => void onConfirm()}
            className={`h-10 rounded-lg px-4 text-sm font-semibold text-white transition disabled:opacity-60 ${
              willDeactivate ? 'bg-rose-600 hover:bg-rose-700' : 'bg-emerald-600 hover:bg-emerald-700'
            }`}
          >
            {isSubmitting
              ? 'Memproses...'
              : willDeactivate
                ? 'Nonaktifkan'
                : 'Aktifkan'}
          </button>
        </div>
      }
    >
      <p className="text-sm leading-6 text-slate-600">
        {willDeactivate
          ? `${user.name} tidak dapat mengakses sistem setelah akun dinonaktifkan.`
          : `${user.name} akan kembali dapat mengakses sistem setelah akun diaktifkan.`}
      </p>
      {error && <p role="alert" className="mt-3 text-sm text-rose-700">{error}</p>}
    </Modal>
  );
}
