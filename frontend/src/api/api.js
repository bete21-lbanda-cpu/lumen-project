import axios from "axios";
import { reportArchiveAdapter } from "../reportArchiveAdapter";

export const reportArchive = import.meta.env.VITE_REPORT_ARCHIVE !== "false" && !import.meta.env.VITE_API_BASE_URL;
export const acquisitionHealthUrl = reportArchive ? import.meta.env.BASE_URL + "archive-health.json" : "/local-acquisition-health";

const demoMode = import.meta.env.VITE_DEMO_MODE === "true";
const apiBaseUrl = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";
const loopbackHosts = new Set(["127.0.0.1", "[::1]"]);
export const safeDemoMode = reportArchive || demoMode && loopbackHosts.has(window.location.hostname)
  && loopbackHosts.has(new URL(apiBaseUrl).hostname);
let demoToken = null;
let demoTokenExpiry = 0;
let demoTokenRequest = null;

const api = axios.create({
    baseURL: apiBaseUrl,
    timeout: 30000,
    ...(reportArchive && { adapter: reportArchiveAdapter }),
});

api.interceptors.request.use(async (config) => {
    if (reportArchive) return config;
    if (demoMode && !safeDemoMode) throw new Error("Unsafe local demo configuration");
    if (safeDemoMode && Date.now() >= demoTokenExpiry) demoToken = null;
    if (safeDemoMode && !demoToken) {
        if (!demoTokenRequest) {
            demoTokenRequest = axios.post(`${apiBaseUrl}/auth/demo-session`)
              .then(({ data }) => {
                  demoToken = data.access_token;
                  demoTokenExpiry = Date.now() + (data.expires_in - 30) * 1000;
              }).finally(() => { demoTokenRequest = null; });
        }
        await demoTokenRequest;
    }
    const token = safeDemoMode ? demoToken : localStorage.getItem("access_token");
    if (token) config.headers.Authorization = `Bearer ${token}`;
    return config;
});

export const forecastApi = axios.create({ baseURL: apiBaseUrl, timeout: 30000, ...(reportArchive && { adapter: reportArchiveAdapter }) });
forecastApi.interceptors.request.use((config) => {
    if (reportArchive) return config;
    if (!loopbackHosts.has(window.location.hostname) || !loopbackHosts.has(new URL(apiBaseUrl).hostname)) {
        throw new Error("Forecast operator credentials require a loopback connection.");
    }
    return config;
});

export default api;
