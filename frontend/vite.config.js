import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
// 개발: /api, /ws 를 FastAPI로 프록시 → 동일 출처처럼 사용, CORS 단순화.
// 백엔드 포트는 VITE_PROXY_TARGET 으로 override (기본 http://localhost:8000)
var target = process.env.VITE_PROXY_TARGET || "http://localhost:8000";
var wsTarget = target.replace(/^http/, "ws");
export default defineConfig({
    plugins: [react()],
    server: {
        port: 5173,
        proxy: {
            "/api": { target: target, changeOrigin: true },
            "/ws": { target: wsTarget, ws: true },
        },
    },
});
