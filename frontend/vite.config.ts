import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const gateway = "http://127.0.0.1:8000";
const paths = [
  "/auth", "/session", "/wallet", "/merchants", "/mandates", "/assistant", "/tasks", "/decisions",
  "/offers", "/webauthn", "/audit", "/agents", "/shops", "/lab", "/health",
];

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: { proxy: Object.fromEntries(paths.map((path) => [path, gateway])) },
});
