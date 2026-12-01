import { useSyncExternalStore } from "react";

let requestActive = false;
const subscribers = new Set();

function subscribe(listener) {
  subscribers.add(listener);
  return () => subscribers.delete(listener);
}

function snapshot() {
  return requestActive;
}

function publish() {
  subscribers.forEach((listener) => listener());
}

export function useForecastRequestBusy() {
  return useSyncExternalStore(subscribe, snapshot, () => false);
}

export async function withForecastRequestLock(request) {
  if (requestActive) throw new Error("Another frozen-model forecast request is already running.");
  requestActive = true;
  publish();
  try {
    return await request();
  } finally {
    requestActive = false;
    publish();
  }
}
