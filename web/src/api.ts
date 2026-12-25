export type Profile = {
  diet: string;
  allergens: string[];
  budget: number;
  address: string;
  city: string;
  lat?: number | null;
  lon?: number | null;
};
export type Dish = {
  dish_id: string;
  name: string;
  price: number;
  spice_level: number;
  diet: string;
  allergens: string[] | null;
  eta: number;
  jain_friendly: boolean;
  blocked_reason?: string | null;
  dish_rating?: number | null;
};
export type Venue = {
  restaurant_id: string;
  name: string;
  cuisine: string;
  rating: number;
  dishes: Dish[];
  distance_km: number;
  is_open: boolean;
};
export type Cart = {
  restaurant_id: string;
  restaurant: string;
  items: (Dish & { quantity: number; subtotal: number })[];
  total: number;
  eta: number;
  budget: number;
  issue?: string;
  version: number;
  address: string;
};
export type Order = {
  cart: Cart;
  order_id: string;
  placed_at: number;
  seconds_left: number;
  status: string;
  cancellable: boolean;
};
export type Trace = { name: string; ms?: number; ok?: boolean };
export type Message = {
  role: string;
  text: string;
  trace?: Trace[];
  options?: Dish[];
  selection?: {
    phase: "browse" | "more" | "choose";
    version: number;
    max_price?: number | null;
    page: number;
    pages: number;
  };
};
export const token = () => sessionStorage.getItem("twiggy") || "";
const config = (import.meta as any).env;
const base = (config.VITE_API_URL || "").replace(/\/$/, "");
export async function request(
  path: string,
  method = "GET",
  body?: unknown,
  signal?: AbortSignal,
) {
  const res = await fetch(base + path, {
    method,
    signal,
    headers: {
      "Content-Type": "application/json",
      ...(token() ? { Authorization: "Bearer " + token() } : {}),
    },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) {
    if (res.status === 401 && token()) {
      sessionStorage.removeItem("twiggy");
      location.reload();
    }
    const error = await res.json().catch(() => ({}));
    throw Error(
      typeof error.detail === "string"
        ? error.detail
        : error.detail?.[0]?.msg ||
            "The server could not complete the request.",
    );
  }
  return res;
}
export async function api(path: string, method = "GET", body?: unknown) {
  return (await request(path, method, body)).json();
}
export async function stream(
  path: string,
  cb: (name: string, data: any) => void,
  body?: unknown,
  signal?: AbortSignal,
) {
  const response = await request(path, body ? "POST" : "GET", body, signal);
  const reader = response
    .body!.pipeThrough(new TextDecoderStream())
    .getReader();
  let buffer = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += value;
    const events = buffer.split("\n\n");
    buffer = events.pop()!;
    for (const event of events) {
      const [name, data] = event.split("\n");
      if (data?.startsWith("data: "))
        cb(name.slice(7), JSON.parse(data.slice(6)));
    }
  }
}
