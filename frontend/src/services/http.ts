import axios, { AxiosError, AxiosInstance } from "axios";
import { message } from "antd";

const TOKEN_KEY = "smartspend_token";

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string | null): void {
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

export const api: AxiosInstance = axios.create({
  baseURL: (import.meta.env.VITE_API_URL as string | undefined) || "",
  timeout: 600_000, // Ollama chạy local có thể mất 1-3 phút cho câu trả lời đầu tiên
});

api.interceptors.request.use((config) => {
  const token = getToken();
  if (token) {
    config.headers = config.headers || {};
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

let handling401 = false;

api.interceptors.response.use(
  (response) => response,
  (error: AxiosError<{ detail?: string; errors?: { field: string; message: string }[] }>) => {
    const status = error.response?.status;
    const detail = error.response?.data?.detail;
    if (status === 401 && !handling401) {
      handling401 = true;
      setToken(null);
      if (!window.location.pathname.startsWith("/login")) {
        message.warning("Phiên đăng nhập đã hết hạn, vui lòng đăng nhập lại.");
        window.location.href = "/login";
      }
      setTimeout(() => {
        handling401 = false;
      }, 1500);
    } else if (status && status >= 500) {
      message.error(typeof detail === "string" ? detail : "Máy chủ gặp lỗi, vui lòng thử lại sau.");
    } else if (status === 422) {
      const errs = error.response?.data?.errors;
      if (errs?.length) {
        message.error(`${errs[0].field ? errs[0].field + ": " : ""}${errs[0].message}`);
      } else {
        message.error(typeof detail === "string" ? detail : "Dữ liệu không hợp lệ");
      }
    } else if (detail) {
      message.error(typeof detail === "string" ? detail : "Yêu cầu thất bại");
    } else if (error.code === "ECONNABORTED") {
      message.error("Yêu cầu quá thời gian chờ. AI local có thể đang tải model, hãy thử lại.");
    } else if (!error.response) {
      message.error("Không kết nối được backend. Hãy kiểm tra backend đã chạy chưa.");
    }
    return Promise.reject(error);
  }
);

export function errorMessage(error: unknown, fallback = "Có lỗi xảy ra"): string {
  const err = error as AxiosError<{ detail?: string }>;
  const detail = err?.response?.data?.detail;
  return typeof detail === "string" ? detail : fallback;
}
