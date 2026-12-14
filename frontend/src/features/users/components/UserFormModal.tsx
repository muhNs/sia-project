import { useId, useState, type FormEvent } from "react";
import { Modal } from "@/components/ui/Modal";
import type {
  CreateUserPayload,
  UpdateUserPayload,
  User,
  UserRole,
  UserStatus,
} from "../types/user.types";

interface Props {
  user?: User | null;
  isSubmitting: boolean;
  error?: string | null;
  onClose: () => void;
  onCreate: (payload: CreateUserPayload) => Promise<void>;
  onUpdate: (id: number, payload: UpdateUserPayload) => Promise<void>;
}
export function UserFormModal({
  user,
  isSubmitting,
  error,
  onClose,
  onCreate,
  onUpdate,
}: Props) {
  const isEditing = Boolean(user);
  const formId = useId();
  const [name, setName] = useState(user?.name ?? "");
  const [email, setEmail] = useState(user?.email ?? "");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [role, setRole] = useState<UserRole>(user?.role ?? "ACCOUNTANT");
  const [status, setStatus] = useState<UserStatus>(user?.status ?? "ACTIVE");
  const [formError, setFormError] = useState<string | null>(null);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setFormError(null);
    if (!name.trim() || !email.trim()) {
      setFormError("Nama dan email wajib diisi.");
      return;
    }
    if (!email.includes("@")) {
      setFormError("Format email belum valid.");
      return;
    }
    try {
      if (user) {
        await onUpdate(user.id, {
          name: name.trim(),
          email: email.trim(),
          role,
          status,
        });
      } else {
        if (password.length < 8 || password.length > 128) {
          setFormError("Password harus terdiri dari 15â€“128 karakter.");
          return;
        }
        if (password !== confirmPassword) {
          setFormError("Konfirmasi password tidak sama.");
          return;
        }
        await onCreate({
          name: name.trim(),
          email: email.trim(),
          password,
          role,
        });
      }
    } catch {
      // Kesalahan mutasi ditampilkan dari hook/API.
    }
  }

  const inputClass =
    "mt-1.5 min-h-11 w-full rounded-lg border border-slate-300 bg-white px-3 text-base text-slate-900 outline-none transition placeholder:text-slate-400 focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100";

  return (
    <Modal
      open
      onClose={onClose}
      title={isEditing ? "Edit Pengguna" : "Tambah Pengguna"}
      description={
        isEditing
          ? "Perbarui identitas, peran, atau status pengguna."
          : "Tambahkan akun pengguna baru ke dalam sistem."
      }
      maxWidthClass="sm:max-w-lg"
      footer={
        <div className="flex justify-end gap-3">
          <button
            type="button"
            onClick={onClose}
            className="min-h-11 rounded-lg border border-slate-300 bg-white px-4 text-sm font-semibold text-slate-700 transition hover:bg-slate-50"
          >
            Batal
          </button>
          <button
            type="submit"
            form={formId}
            disabled={isSubmitting}
            className="min-h-11 rounded-lg bg-indigo-600 px-4 text-sm font-semibold text-white shadow-sm transition hover:bg-indigo-700 disabled:cursor-wait disabled:opacity-60"
          >
            {isSubmitting
              ? "Menyimpan…"
              : isEditing
                ? "Simpan perubahan"
                : "Tambah pengguna"}
          </button>
        </div>
      }
    >
      <form id={formId} onSubmit={handleSubmit} className="space-y-4">
        {(formError || error) && (
          <div
            role="alert"
            className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2.5 text-sm text-rose-700"
          >
            {formError || error}
          </div>
        )}
        <label className="block text-sm font-medium text-slate-700">
          Nama lengkap{" "}
          <span aria-hidden="true" className="text-rose-600">
            *
          </span>
          <input
            name="full-name"
            required
            maxLength={100}
            autoComplete="name"
            value={name}
            onChange={(event) => setName(event.target.value)}
            placeholder="Masukkan nama lengkap"
            className={inputClass}
          />
        </label>
        <label className="block text-sm font-medium text-slate-700">
          Email{" "}
          <span aria-hidden="true" className="text-rose-600">
            *
          </span>
          <input
            name="email"
            required
            maxLength={150}
            type="email"
            autoComplete="email"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            placeholder="nama@perusahaan.com"
            className={inputClass}
          />
        </label>
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="block text-sm font-medium text-slate-700">
            Peran{" "}
            <span aria-hidden="true" className="text-rose-600">
              *
            </span>
            <select
              name="role"
              value={role}
              onChange={(event) => setRole(event.target.value as UserRole)}
              className={inputClass}
            >
              <option value="ACCOUNTANT">Akuntan</option>
              <option value="ADMIN">Admin</option>
            </select>
          </label>
          {isEditing && (
            <label className="block text-sm font-medium text-slate-700">
              Status
              <select
                name="status"
                value={status}
                onChange={(event) =>
                  setStatus(event.target.value as UserStatus)
                }
                className={inputClass}
              >
                <option value="ACTIVE">Aktif</option>
                <option value="INACTIVE">Tidak aktif</option>
              </select>
            </label>
          )}
        </div>
        {!isEditing && (
          <div className="grid gap-4 sm:grid-cols-2">
            <label className="block text-sm font-medium text-slate-700">
              Password{" "}
              <span aria-hidden="true" className="text-rose-600">
                *
              </span>
              <input
                name="password"
                required
                minLength={8}
                maxLength={128}
                type="password"
                autoComplete="new-password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                aria-describedby={`${formId}-password-hint`}
                className={inputClass}
              />
              <span
                id={`${formId}-password-hint`}
                className="mt-1 block text-xs text-slate-500"
              >
                Gunakan 15â€“128 karakter.
              </span>
            </label>
            <label className="block text-sm font-medium text-slate-700">
              Konfirmasi password{" "}
              <span aria-hidden="true" className="text-rose-600">
                *
              </span>
              <input
                name="password-confirmation"
                required
                minLength={8}
                maxLength={128}
                type="password"
                autoComplete="new-password"
                value={confirmPassword}
                onChange={(event) => setConfirmPassword(event.target.value)}
                className={inputClass}
              />
            </label>
          </div>
        )}
      </form>
    </Modal>
  );
}
