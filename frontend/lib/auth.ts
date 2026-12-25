import { AuthResponse, UserRole } from "@/types";

const TOKEN_KEY = "mednexora_token";
const USER_KEY = "mednexora_user";
const LOCATION_KEY = "mednexora_location";

export const getStoredToken = (): string | null => {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(TOKEN_KEY);
};

export const getStoredUser = (): AuthResponse | null => {
  if (typeof window === "undefined") return null;
  const user = localStorage.getItem(USER_KEY);
  if (!user) return null;
  try {
    return JSON.parse(user);
  } catch {
    return null;
  }
};

export const setAuthSession = (authData: AuthResponse): void => {
  if (typeof window === "undefined") return;
  localStorage.setItem(TOKEN_KEY, authData.access_token);
  localStorage.setItem(USER_KEY, JSON.stringify(authData));
};

export const updateStoredUser = (updates: Partial<AuthResponse>): void => {
  if (typeof window === "undefined") return;
  const current = getStoredUser();
  if (current) {
    const updated = { ...current, ...updates };
    localStorage.setItem(USER_KEY, JSON.stringify(updated));
  }
};

export const clearAuthSession = (): void => {
  if (typeof window === "undefined") return;
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(USER_KEY);
  localStorage.removeItem(LOCATION_KEY);
};

export const getStoredLocation = (): { latitude: number; longitude: number; name: string } | null => {
  if (typeof window === "undefined") return null;
  const loc = localStorage.getItem(LOCATION_KEY);
  if (!loc) return null;
  try {
    return JSON.parse(loc);
  } catch {
    return null;
  }
};

export const setStoredLocation = (location: { latitude: number; longitude: number; name: string }): void => {
  if (typeof window === "undefined") return;
  localStorage.setItem(LOCATION_KEY, JSON.stringify(location));
};
