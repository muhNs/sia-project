# Pilihan Model AI Agent (Frontend)

1. Ambil `GET /api/v1/ai-agent/models` dengan cookie login (`credentials: "include"`). Tampilkan `items` sesuai urutan respons; pilihan ketiga adalah **GPT-OSS 120B (Groq)** dengan `model_key: "gpt_oss_120b"`.
2. Saat membuat sesi, kirim `POST /api/v1/ai-agent/threads` dengan body `{"message":"...","model_key":"gpt_oss_120b"}`. Untuk mengganti model sesi aktif, kirim `PATCH /api/v1/ai-agent/threads/{thread_id}/model` dengan body `{"model_key":"gpt_oss_120b"}`.

Untuk `POST`/`PATCH`, sertakan `X-Requested-With: XMLHttpRequest` dan origin yang diizinkan. Jangan simpan atau kirim API key dari frontend. Jika opsi tidak muncul di `items`, jangan tampilkan sebagai pilihan.
