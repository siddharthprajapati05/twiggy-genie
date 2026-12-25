import React, { useState, useEffect, useRef, FormEvent } from "react";
import { createRoot } from "react-dom/client";
import {
  ArrowUp,
  CookingPot,
  Soup,
  Salad,
  Fish,
  Sandwich,
  IceCreamBowl,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Clock3,
  CircleCheck,
  Flame,
  History,
  Leaf,
  MapPin,
  MessageCircle,
  Mic,
  Minus,
  Plus,
  ShoppingBag,
  Sparkles,
  Store,
  UserRound,
  Volume2,
  VolumeX,
  X,
  ShieldCheck,
  UsersRound,
  LogOut,
  Utensils,
  Search,
  LoaderCircle,
  Star,
  Trash2,
  Check,
  ReceiptText,
} from "lucide-react";
import {
  api,
  stream,
  token,
  Profile,
  Cart,
  Order,
  Venue,
  Dish,
  Message,
} from "./api";
import { Bowl } from "./Art";
import "@fontsource-variable/dm-sans";
import "@fontsource-variable/fraunces";
import "./style.css";

const defaults: Profile = {
  city: "Delhi",
  diet: "veg",
  budget: 500,
  allergens: [],
  address: "",
};
const diets: Record<string, string> = {
  veg: "Vegetarian",
  nonveg: "Non-vegetarian",
  jain: "Jain",
  eggetarian: "Eggetarian",
};
const status = (s: string) => s.toLowerCase().replaceAll("_", " ");
const active = (o: Order) => !["CANCELLED", "DELIVERED"].includes(o.status);
function Brand() {
  return (
    <div className="brand">
      <img alt="" src="/mark.svg" />
      twiggy <em>genie</em>
    </div>
  );
}
function Account({
  profile,
  save,
  guest,
  mode,
  busy,
}: {
  profile: Profile;
  save: (p: Profile, mode: string, email: string, pw: string) => void;
  guest: boolean;
  mode: string;
  busy: boolean;
}) {
  const [tab, setTab] = useState(mode),
    [p, setP] = useState(profile),
    [email, setE] = useState(""),
    [pw, setPw] = useState(""),
    [all, setAll] = useState(p.allergens.join(", "));
  return (
    <form
      className="account"
      onSubmit={(e) => {
        e.preventDefault();
        save(
          {
            ...p,
            allergens: all
              .split(",")
              .map((a) => a.trim())
              .filter(Boolean),
          },
          tab,
          email,
          pw,
        );
      }}
    >
      <h2>
        {tab === "login"
          ? "Welcome back"
          : tab === "profile"
            ? "Your preferences"
            : "Create an account"}
      </h2>
      {tab !== "profile" && (
        <>
          <label>
            Email
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setE(e.target.value)}
            />
          </label>
          <label>
            Password
            <input
              type="password"
              minLength={8}
              required
              value={pw}
              onChange={(e) => setPw(e.target.value)}
            />
          </label>
        </>
      )}
      {tab !== "login" && (
        <>
          <div className="pair">
            <label>
              City
              <input
                required
                list="cities"
                value={p.city}
                onChange={(e) =>
                  setP({ ...p, city: e.target.value, lat: null, lon: null })
                }
              />
            </label>
            <datalist id="cities">
              {[
                "Delhi",
                "Bengaluru",
                "Hyderabad",
                "Mumbai",
                "Pune",
                "Chennai",
              ].map((c) => (
                <option key={c}>{c}</option>
              ))}
            </datalist>
            <label>
              Budget (₹)
              <input
                type="number"
                required
                min={1}
                max={1000000}
                value={p.budget || ""}
                onChange={(e) => setP({ ...p, budget: +e.target.value })}
              />
            </label>
          </div>
          <label>
            Delivery address
            <input
              placeholder="House, street, neighbourhood"
              value={p.address}
              onChange={(e) => setP({ ...p, address: e.target.value })}
            />
          </label>
          <label>
            Diet
            <select
              value={p.diet}
              onChange={(e) => setP({ ...p, diet: e.target.value })}
            >
              {Object.entries(diets).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
          </label>
          <label>
            Allergens to avoid
            <input
              placeholder="Peanuts, milk, soy"
              value={all}
              onChange={(e) => setAll(e.target.value)}
            />
          </label>
          {tab === "profile" && (
            <small>
              Saving preferences clears your cart and chat. Past orders stay in
              your history.
            </small>
          )}
        </>
      )}
      <button className="primary" disabled={busy}>
        {tab === "profile"
          ? "Save preferences"
          : tab === "login"
            ? "Sign in"
            : "Sign up"}
      </button>
      {tab !== "login" && guest && (
        <button type="button" onClick={() => setTab("login")}>
          Already registered? Sign in
        </button>
      )}
      {tab !== "signup" && guest && (
        <button type="button" onClick={() => setTab("signup")}>
          Create an account
        </button>
      )}
      {token() && (
        <button
          type="button"
          onClick={() => {
            sessionStorage.clear();
            location.reload();
          }}
        >
          <LogOut /> {guest ? "End guest session" : "Sign out"}
        </button>
      )}
    </form>
  );
}
function Tracker({ o, cancel }: { o: Order; cancel: (id: string) => void }) {
  const steps = [
    "PLACED",
    "ACCEPTED",
    "PREPARING",
    "OUT_FOR_DELIVERY",
    "DELIVERED",
  ];
  return (
    <article className="tracker">
      <div className="row">
        <b>{o.cart.restaurant}</b>
        <b>₹{o.cart.total}</b>
      </div>
      <small>
        #{o.order_id.slice(-6).toUpperCase()} ·{" "}
        {new Date(o.placed_at * 1000).toLocaleString()}
      </small>
      <p>{o.cart.items.map((x) => x.quantity + " × " + x.name).join(", ")}</p>
      <div className="steps">
        {steps.map((s, i) => (
          <i key={s} className={i <= steps.indexOf(o.status) ? "lit" : ""} />
        ))}
      </div>
      <div className="row">
        <strong className="capitalize">{status(o.status)}</strong>
        {active(o) && <small>Demo · {o.seconds_left}s left</small>}
        {o.cancellable && (
          <button className="tiny" onClick={() => cancel(o.order_id)}>
            Cancel
          </button>
        )}
      </div>
    </article>
  );
}
function LineInfo({ d }: { d: Dish }) {
  return (
    <small>
      {d.jain_friendly ? "Jain" : diets[d.diet]} · {d.eta} min · Spice{" "}
      {d.spice_level}/5
      <br />
      {d.allergens?.length
        ? "Contains " + d.allergens.join(", ")
        : d.allergens
          ? "No listed allergens"
          : "Allergens unknown"}
    </small>
  );
}
function DishChoices({
  message,
  cart,
  busy,
  send,
}: {
  message: Message;
  cart: Cart;
  busy: boolean;
  send: (text: string) => void;
}) {
  const { selection, options = [] } = message;
  if (!selection || selection.version !== cart.version) return null;
  const shopping = selection.phase !== "browse";
  return (
    <div className={shopping ? "extras" : "dish-browser"}>
      {shopping && (
        <div className="extras-heading">
          <Sparkles />
          {options.length ? "Add to your meal" : "Your cart"}
          <span>
            ₹{Number((cart.budget - cart.total).toFixed(2))} left for this order
          </span>
        </div>
      )}
      {selection.max_price != null && (
        <small>Up to ₹{selection.max_price} per dish</small>
      )}
      {!!options.length && (
        <div className="options">
          {options.map((d, j) => (
            <button
              disabled={busy}
              key={d.dish_id}
              onClick={() => send("Option " + (j + 1))}
            >
              {shopping && <Plus aria-hidden="true" />}
              {shopping ? "Add " : `${j + 1}. `}
              {d.name} · ₹{d.price}
              <LineInfo d={d} />
            </button>
          ))}
        </div>
      )}
      {selection.pages > 1 && (
        <div className="dish-pages" role="group" aria-label="Browse dishes">
          <button
            disabled={busy || selection.page === 1}
            onClick={() => send("Previous options")}
          >
            <ChevronLeft /> Previous
          </button>
          <small>
            {selection.page} of {selection.pages}
          </small>
          <button disabled={busy} onClick={() => send("Show more")}>
            {selection.page === selection.pages ? "Start over" : "Show more"}
            <ChevronRight />
          </button>
        </div>
      )}
      {shopping && (
        <div className="extras-actions">
          {selection.phase === "more" && (
            <button
              className="primary"
              disabled={busy}
              onClick={() => send("Yes, add more")}
            >
              Yes, add more
            </button>
          )}
          <button
            className="outline"
            disabled={busy}
            onClick={() => send("No, review cart")}
          >
            No, review cart
          </button>
        </div>
      )}
    </div>
  );
}
const cuisines: Record<string, [typeof Store, string, string]> = {
  "South Indian": [CookingPot, "#ffdfb9", "#99441e"],
  "North Indian": [Soup, "#f9d7c1", "#98391b"],
  Chinese: [Utensils, "#ffd4cb", "#a43827"],
  Biryani: [CookingPot, "#ffe29c", "#855007"],
  "Street Food": [Sandwich, "#fbe5b1", "#8b4e12"],
  Healthy: [Salad, "#d8ebc8", "#2b6040"],
  Seafood: [Fish, "#cceae7", "#205958"],
  Desserts: [IceCreamBowl, "#f8dbe4", "#943857"],
};

function Explore({
  add,
  busy,
  city,
  version,
}: {
  add: (id: string) => void;
  busy: boolean;
  city: string;
  version?: number;
}) {
  const [venues, setVenues] = useState<Venue[]>([]);
  const [q, setQ] = useState("");
  const [id, select] = useState("");
  const [dishQuery, searchDishes] = useState("");
  const [onlyEligible, filter] = useState(false);
  const [loading, wait] = useState(true);
  const [error, fail] = useState("");
  const root = useRef<HTMLDivElement>(null);
  const previousScroll = useRef(0);
  useEffect(() => {
    let live = true;
    wait(true);
    fail("");
    api("/api/catalogue")
      .then((x) => {
        if (live) setVenues(x);
      })
      .catch((e) => {
        if (live) fail(e.message);
      })
      .finally(() => {
        if (live) wait(false);
      });
    return () => {
      live = false;
    };
  }, [city, version]);

  React.useLayoutEffect(() => {
    const panel = root.current?.parentElement;
    if (panel) panel.scrollTop = id ? 0 : previousScroll.current;
  }, [id]);

  const venue = venues.find((v) => v.restaurant_id === id);
  const term = q.trim().toLowerCase();
  const matches = venues.filter((v) =>
    [
      v.name,
      v.cuisine,
      v.restaurant_id,
      ...v.dishes.map((d) => d.name + " " + d.dish_id),
    ].some((value) => value.toLowerCase().includes(term)),
  );
  const dishes =
    venue?.dishes.filter(
      (d) =>
        (!onlyEligible || !d.blocked_reason) &&
        (d.name + " " + d.dish_id)
          .toLowerCase()
          .includes(dishQuery.trim().toLowerCase()),
    ) || [];

  return (
    <div className="explore" ref={root}>
      {error && <p role="alert">{error}</p>}
      {venue ? (
        <>
          <button className="back" onClick={() => select("")}>
            ← All restaurants
          </button>
          <h2>{venue.name}</h2>
          <p className="menu-caption">
            {venue.cuisine} · {venue.distance_km} km ·{" "}
            {venue.is_open ? "Open" : "Closed"} · {venue.dishes.length} dishes
          </p>
          <label className="search">
            <Search />
            <input
              type="search"
              value={dishQuery}
              onChange={(e) => searchDishes(e.target.value)}
              placeholder="Search this menu"
              aria-label="Search this menu"
            />
          </label>
          <div className="menu-switch" aria-label="Menu filters" role="group">
            <button aria-pressed={!onlyEligible} onClick={() => filter(false)}>
              Full menu
            </button>
            <button aria-pressed={onlyEligible} onClick={() => filter(true)}>
              Can add now
            </button>
          </div>
          {!dishes.length && <p>No dishes match these filters.</p>}
          <div className="menu-grid">
            {dishes.map((d) => (
              <article key={d.dish_id} className="menu-item">
                <div className="row">
                  <b>{d.name}</b>
                  <strong>₹{d.price}</strong>
                </div>
                <LineInfo d={d} />
                <small>
                  {d.dish_id}
                  {d.dish_rating != null && <> · ★ {d.dish_rating}</>}
                </small>
                {d.blocked_reason ? (
                  <small className="menu-reason">{d.blocked_reason}</small>
                ) : (
                  <button
                    disabled={busy || loading || !!error || !venue.is_open}
                    className="outline"
                    onClick={() => add(d.dish_id)}
                  >
                    <Plus /> Add
                  </button>
                )}
              </article>
            ))}
          </div>
        </>
      ) : (
        <>
          <h2>Restaurants in {city}</h2>
          <label className="search">
            <Search />
            <input
              type="search"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Find a dish, cuisine or restaurant"
              aria-label="Search restaurants and dishes"
            />
          </label>
          <p className="results-count" aria-live="polite">
            {loading
              ? "Finding nearby kitchens…"
              : !matches.length
                ? "No matches. Try another search."
                : matches.length +
                  (matches.length === 1 ? " restaurant" : " restaurants") +
                  " · Select a card to see the full menu"}
          </p>
          <div className="venue-grid">
            {matches.map((v) => {
              const [Icon, backgroundColor, color] = cuisines[v.cuisine] || [
                Store,
                "#e2ead4",
                "#305643",
              ];
              return (
                <button
                  key={v.restaurant_id}
                  className="venue-card"
                  onClick={() => {
                    previousScroll.current =
                      root.current?.parentElement?.scrollTop || 0;
                    searchDishes("");
                    filter(false);
                    select(v.restaurant_id);
                  }}
                >
                  <span
                    className="venue-cover"
                    style={{ backgroundColor, color }}
                  >
                    <Icon aria-hidden="true" />
                    <span className="rating">
                      <Star />
                      {v.rating}
                    </span>
                  </span>
                  <span className="venue-body">
                    <b>{v.name}</b>
                    <small>
                      {v.cuisine} · {v.distance_km} km
                    </small>
                    <span className="venue-action">
                      <span className={v.is_open ? "" : "closed"}>
                        {v.is_open ? "Open" : "Closed"}
                      </span>
                      <span>
                        View {v.dishes.length} dishes <ChevronRight />
                      </span>
                    </span>
                  </span>
                </button>
              );
            })}
          </div>
        </>
      )}
    </div>
  );
}

function Join({ code, close }: { code: string; close: () => void }) {
  const [result, set] = useState<{ restaurant: string; dishes: Dish[] }>(),
    [note, tell] = useState(""),
    [busy, wait] = useState(false);
  useEffect(() => {
    api("/api/group/contribute", "POST", { code })
      .then(set)
      .catch((e) => tell(e.message));
  }, [code]);
  async function add(d: Dish) {
    wait(true);
    try {
      await api("/api/group/contribute", "POST", { code, dish_id: d.dish_id });
      tell(d.name + " added to the host’s cart.");
      set(await api("/api/group/contribute", "POST", { code }));
    } catch (e: any) {
      tell(e.message);
    } finally {
      wait(false);
    }
  }
  return (
    <div className="history">
      <h2>Group order</h2>
      <p>
        {result?.restaurant} · Only the host checks out. Your own dietary
        preferences also apply.
      </p>
      <button className="back" onClick={close}>
        Back to my cart
      </button>
      {note && <div className="note">{note}</div>}
      {result && !result.dishes.length && (
        <p>There are no more compatible dishes within the remaining budget.</p>
      )}
      {result?.dishes.map((d) => (
        <article key={d.dish_id} className="dish row">
          <div>
            <b>
              {d.name} · ₹{d.price}
            </b>
            <LineInfo d={d} />
          </div>
          <button className="outline" disabled={busy} onClick={() => add(d)}>
            Add
          </button>
        </article>
      ))}
    </div>
  );
}
function App() {
  const [health, setHealth] = useState<any>(),
    [profile, setP] = useState<Profile>(),
    [guest, setGuest] = useState(false);
  const [error, fail] = useState(""),
    [page, go] = useState("Chat"),
    [modal, open] = useState(""),
    [busy, wait] = useState(false);
  const [cart, setCart] = useState<Cart>(),
    [orders, setOrders] = useState<Order[]>([]),
    [messages, setMessages] = useState<Message[]>([]);
  const [text, setText] = useState(""),
    [pending, confirm] = useState(false),
    [speak, volume] = useState(false),
    [listening, listen] = useState(false);
  const bottom = useRef<HTMLDivElement>(null),
    input = useRef<HTMLInputElement>(null);
  const current = orders.find(active);
  const [invite, setInvite] = useState(""),
    [copied, copy] = useState(false);
  const [join, joining] = useState(
    new URLSearchParams(location.hash.slice(1)).get("join"),
  );
  const [showJoin, show] = useState(!!join);
  const hour = Number(
    new Intl.DateTimeFormat("en-GB", {
      timeZone: "Asia/Kolkata",
      hour: "2-digit",
      hourCycle: "h23",
    }).format(new Date()),
  );
  const meal =
    hour < 11
      ? "breakfast"
      : hour < 16
        ? "lunch"
        : hour < 19
          ? "snacks"
          : "dinner";
  useEffect(() => {
    if (!invite || busy) return;
    const timer = setInterval(
      () =>
        api("/api/cart")
          .then((c) => {
            if (c.version !== cart?.version) {
              setCart(c);
              confirm(false);
              if (!c.items.length || c.restaurant_id !== cart?.restaurant_id)
                setInvite("");
            }
          })
          .catch(() => {}),
      3000,
    );
    return () => clearInterval(timer);
  }, [invite, busy, cart]);
  function share() {
    act(async () => {
      if (invite) {
        await api("/api/group/invite", "DELETE");
        setInvite("");
        return;
      }
      const { code } = await api("/api/group/invite", "POST");
      setInvite(location.origin + location.pathname + "#join=" + code);
      copy(false);
    });
  }
  function closeJoin() {
    show(false);
    joining(null);
    window.history.replaceState(null, "", location.pathname);
  }

  async function refresh() {
    const [p, c, o, m] = await Promise.all(
      ["/api/profile", "/api/cart", "/api/orders", "/api/chat"].map((url) =>
        api(url),
      ),
    );
    setP(p);
    setCart(c);
    setOrders(o.orders);
    setMessages(m.messages);
    setGuest(sessionStorage.getItem("guest") === "1");
  }
  useEffect(() => {
    api("/health")
      .then(async (h) => {
        setHealth(h);
        if (!token() && h.eval) {
          const t = await api("/api/eval/token", "POST", defaults);
          sessionStorage.setItem("twiggy", t.token);
          sessionStorage.setItem("guest", "1");
        }
        if (token()) await refresh();
        else open("signup");
      })
      .catch((e) => fail(e.message));
  }, []);
  useEffect(() => {
    if (!current) return;
    const controller = new AbortController();
    let handle: number | undefined;
    const connect = () =>
      stream(
        "/api/orders/" + current.order_id + "/events",
        (_, o) =>
          setOrders((old) =>
            old.map((x) => (x.order_id === o.order_id ? o : x)),
          ),
        undefined,
        controller.signal,
      ).catch(() => {
        if (!controller.signal.aborted)
          handle = window.setTimeout(connect, 2500);
      });
    connect();
    return () => {
      controller.abort();
      clearTimeout(handle);
    };
  }, [current?.order_id]);
  useEffect(() => {
    if (page === "Chat" && messages.length)
      bottom.current?.scrollIntoView({ block: "end" });
  }, [messages, page, pending]);
  async function act(fn: () => Promise<void>) {
    if (busy) return;
    wait(true);
    fail("");
    try {
      await fn();
    } catch (e: any) {
      fail(e.message);
    } finally {
      wait(false);
    }
  }
  function save(p: Profile, mode: string, email: string, password: string) {
    act(async () => {
      if (mode === "profile") await api("/api/profile", "PATCH", p);
      else {
        const t = await api(
          "/api/auth/" + mode,
          "POST",
          mode === "signup"
            ? { email, password, profile: p }
            : { email, password },
        );
        sessionStorage.setItem("twiggy", t.token);
        sessionStorage.removeItem("guest");
      }
      confirm(false);
      setInvite("");
      await refresh();
      open("");
      go("Chat");
    });
  }
  function edit(dish_id: string, quantity = 1, operation = "add") {
    act(async () => {
      const c = await api("/api/cart/items", "POST", {
        dish_id,
        quantity,
        operation,
      });
      setCart(c);
      confirm(false);
      if (!c.items.length) setInvite("");
      if (operation === "add") open("cart");
    });
  }
  function cancel(id: string) {
    act(async () => {
      const o = await api("/api/orders/" + id + "/cancel", "POST");
      setOrders((old) => old.map((x) => (x.order_id === id ? o : x)));
      setMessages((old) => [
        ...old,
        {
          role: "assistant",
          text: "Order #" + id.slice(-6).toUpperCase() + " cancelled.",
        },
      ]);
    });
  }
  function send(value: string) {
    if (!value.trim() || busy) return;
    act(async () => {
      setText("");
      go("Chat");
      open("");
      confirm(false);
      let reply: Message = { role: "assistant", text: "", trace: [] };
      setMessages((m) => [...m, { role: "user", text: value }, reply]);
      await stream(
        "/api/chat",
        (kind, data) => {
          if (kind === "delta")
            reply = { ...reply, text: reply.text + data.text };
          if (kind === "tool_start")
            reply = { ...reply, trace: [...reply.trace!, data] };
          if (kind === "tool_end")
            reply = { ...reply, trace: [...reply.trace!.slice(0, -1), data] };
          if (kind === "cart") {
            setCart(data);
            if (!data.items.length) setInvite("");
          }
          if (kind === "options") reply = { ...reply, options: data };
          if (kind === "selection") reply = { ...reply, selection: data };
          if (kind === "order")
            setOrders((old) => [
              data,
              ...old.filter((x) => x.order_id !== data.order_id),
            ]);
          if (kind === "error") fail(data.message);
          if (kind === "usage" && data.planner === "local-fallback")
            fail("Gemini unavailable. Used the local planner for this turn.");
          if (kind === "done") {
            confirm(data.awaiting_confirmation);
            if (speak && window.speechSynthesis)
              window.speechSynthesis.speak(
                new SpeechSynthesisUtterance(reply.text),
              );
          }
          setMessages((m) => [...m.slice(0, -1), reply]);
        },
        { message: value },
      );
      setCart(await api("/api/cart"));
    });
  }
  function voice() {
    const speech =
      (window as any).SpeechRecognition ||
      (window as any).webkitSpeechRecognition;
    if (!speech) {
      fail(
        "Voice input is unavailable in this browser. Please type your order.",
      );
      return;
    }
    const r = new speech();
    r.lang = "en-IN";
    r.onresult = (e: any) => {
      setText(e.results[0][0].transcript);
      input.current?.focus();
    };
    r.onerror = () => fail("Check microphone permission or type your message.");
    r.onend = () => listen(false);
    r.start();
    listen(true);
  }
  const count = cart?.items.reduce((n, x) => n + x.quantity, 0) || 0;
  const basket = (
    <aside className="basket">
      <div className="row">
        <h3>
          <ShoppingBag />
          Your cart
        </h3>
        <span className="count">{count}</span>
      </div>
      {!count ? (
        <div className="empty">
          <span className="emptyIcon">
            <ShoppingBag />
            <Sparkles />
          </span>
          <b>Ready when you are</b>
          <p>Ask Genie for a dish or explore nearby kitchens.</p>
          <button
            onClick={() => {
              go("Explore");
              open("");
            }}
          >
            Browse restaurants <ChevronRight />
          </button>
        </div>
      ) : (
        <>
          <h4>{cart!.restaurant}</h4>
          {cart!.items.map((x) => (
            <div key={x.dish_id} className="cartitem">
              <div className="row">
                <b>{x.name}</b>
                <b>₹{x.subtotal}</b>
              </div>
              <LineInfo d={x} />
              <div className="stepper">
                <button
                  disabled={busy}
                  aria-label="Decrease quantity"
                  onClick={() => edit(x.dish_id, x.quantity - 1, "set")}
                >
                  {x.quantity === 1 ? <Trash2 /> : <Minus />}
                </button>
                {x.quantity}
                <button
                  disabled={busy}
                  aria-label="Increase quantity"
                  onClick={() => edit(x.dish_id, x.quantity + 1, "set")}
                >
                  <Plus />
                </button>
              </div>
            </div>
          ))}
          <div className="row total">
            <b>Total</b>
            <b>₹{cart?.total}</b>
          </div>
          <small>
            <Clock3 />
            {cart?.eta} min · {cart?.address}
          </small>
          {cart?.issue && <p>{cart.issue}</p>}
          <button
            disabled={busy || !!cart?.issue}
            className="primary"
            onClick={() => send(pending ? "yes" : "Preview my cart")}
          >
            {pending ? "Yes, confirm" : "Review cart"}
            <ChevronRight />
          </button>
          <button className="share" onClick={share} disabled={busy}>
            <UsersRound />
            {invite ? "Revoke group link" : "Invite friends to add food"}
          </button>
          {invite && (
            <div className="link">
              <small>
                Anyone with this link can add compatible dishes for 30 minutes.
                Only you can check out.
              </small>
              <input
                readOnly
                aria-label="Invite link"
                value={invite}
                onClick={(e) => e.currentTarget.select()}
              />
              <button
                onClick={async () => {
                  try {
                    await navigator.clipboard.writeText(invite);
                    copy(true);
                  } catch {
                    fail("Select and copy the link above.");
                  }
                }}
              >
                {copied ? "Copied" : "Copy link"}
              </button>
            </div>
          )}
        </>
      )}
      <div className="preferences">
        <div className="row">
          <h4>
            <ShieldCheck />
            Your preferences
          </h4>
          <button onClick={() => open("profile")}>Edit</button>
        </div>
        <div className="tags">
          <span>
            <Leaf />
            {diets[profile?.diet || "veg"]}
          </span>
          <span>₹{cart?.budget || profile?.budget} limit</span>
          {profile?.allergens.map((a) => (
            <span key={a}>No {a}</span>
          ))}
        </div>
        <small>
          Allergen checks use menu labels. Cross-contact information is
          unavailable.
        </small>
      </div>
    </aside>
  );
  const account = (
    <Account
      profile={profile || defaults}
      mode={modal || "signup"}
      save={save}
      guest={guest || !profile}
      busy={busy}
    />
  );
  return (
    <>
      <header>
        <div className="bar">
          <Brand />
          <nav>
            {[
              ["Chat", MessageCircle],
              ["Explore", Store],
              ["Orders", ReceiptText],
            ].map(([label, Icon]: any) => (
              <button
                key={label}
                className={page === label ? "selected" : ""}
                onClick={() => go(label)}
              >
                <Icon />
                {label}
              </button>
            ))}
          </nav>
          <div className="actions">
            <button className="location" onClick={() => open("profile")}>
              <MapPin />
              {profile?.city || "Delivery"}
              <ChevronDown />
            </button>
            <button
              className="avatar"
              aria-label="Account and preferences"
              onClick={() => open("profile")}
            >
              <UserRound />
            </button>
            <button className="mobilecart" onClick={() => open("cart")}>
              <ShoppingBag />
              {count}
            </button>
          </div>
        </div>
      </header>
      {error && (
        <button className="toast" onClick={() => fail("")}>
          {error}
          <X />
        </button>
      )}
      {!profile ? (
        <div className="loading">
          {!modal ? <LoaderCircle className="spin" /> : account}
        </div>
      ) : (
        <main>
          <section className="panel">
            {page === "Chat" ? (
              <>
                <div className="scroll">
                  {!messages.length ? (
                    <div className="intro">
                      <section className="hero">
                        <div>
                          <div className="eyebrow">
                            <Sparkles /> MEET YOUR FOOD GENIE
                          </div>
                          <h1>
                            What are you
                            <br />
                            <em>craving?</em>
                          </h1>
                          <p>
                            Tell me your mood, budget or favourite dish. I’ll
                            find a match nearby.
                          </p>
                        </div>
                        <Bowl />
                      </section>
                      <div className="starters">
                        <h3>Try asking Genie</h3>
                        {[
                          [
                            Flame,
                            "Something spicy under ₹300",
                            "Order something spicy under ₹300, in 30 minutes",
                          ],
                          [
                            Clock3,
                            meal[0].toUpperCase() +
                              meal.slice(1) +
                              " in 20 minutes",
                            "Suggest " + meal + " in 20 minutes",
                          ],
                          [
                            Leaf,
                            "Jain options near me",
                            "Suggest Jain options near me",
                          ],
                          [History, "Get my usual", "Order my usual"],
                        ].map(([Icon, label, q]: any) => (
                          <button
                            key={label}
                            onClick={() => send(q)}
                            disabled={busy}
                          >
                            <span>
                              <Icon />
                            </span>
                            {label}
                            <ChevronRight />
                          </button>
                        ))}
                      </div>
                    </div>
                  ) : (
                    <div className="messages">
                      {messages.map((m, i) => (
                        <div key={i} className={"message " + m.role}>
                          {m.role === "assistant" && (
                            <div className="by">
                              <img src="/mark.svg" alt="" />
                              Genie
                            </div>
                          )}
                          {!!m.trace?.length && (
                            <details>
                              <summary>
                                {m.trace.some((t) => t.ok === undefined)
                                  ? "Working…"
                                  : m.trace.length + " tool calls"}{" "}
                                <ChevronDown />
                              </summary>
                              {m.trace.map((x, k) => (
                                <small key={k}>
                                  {x.ok === undefined ? (
                                    <LoaderCircle className="spin" />
                                  ) : x.ok ? (
                                    <Check />
                                  ) : (
                                    <X />
                                  )}
                                  {x.name.replaceAll("_", " ")}{" "}
                                  {x.ms !== undefined && "· " + x.ms + " ms"}
                                </small>
                              ))}
                            </details>
                          )}
                          <div className="bubble">{m.text || "…"}</div>
                          {cart && i === messages.length - 1 && (
                            <DishChoices
                              message={m}
                              cart={cart}
                              busy={busy}
                              send={send}
                            />
                          )}
                        </div>
                      ))}
                      {pending && (
                        <div className="confirm">
                          <button
                            className="primary"
                            disabled={busy}
                            onClick={() => send("Yes")}
                          >
                            Yes, confirm
                          </button>
                          <button disabled={busy} onClick={() => send("No")}>
                            No, keep cart
                          </button>
                        </div>
                      )}
                      {(current || orders[0]) && (
                        <Tracker o={current || orders[0]} cancel={cancel} />
                      )}
                      <div ref={bottom} />
                    </div>
                  )}
                </div>
                <div className="composer">
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      send(text);
                    }}
                  >
                    <input
                      aria-label="Message Genie"
                      maxLength={1200}
                      ref={input}
                      placeholder={
                        listening
                          ? "Listening…"
                          : "Ask Genie for anything to eat…"
                      }
                      value={text}
                      onChange={(e) => setText(e.target.value)}
                    />
                    <button
                      type="button"
                      aria-label="Read replies aloud"
                      aria-pressed={speak}
                      onClick={() => volume(!speak)}
                    >
                      {speak ? <Volume2 /> : <VolumeX />}
                    </button>
                    <button
                      type="button"
                      aria-label="Dictate a message"
                      disabled={listening}
                      onClick={voice}
                    >
                      <Mic />
                    </button>
                    <button
                      className="send"
                      disabled={busy || !text.trim()}
                      aria-label="Send"
                    >
                      {busy ? <LoaderCircle className="spin" /> : <ArrowUp />}
                    </button>
                  </form>
                  <small>
                    {health?.demo ? "Demo menu · " : ""}
                    {health?.planner === "gemini"
                      ? "Gemini"
                      : "Local planner"}{" "}
                    · Simulated orders only
                  </small>
                </div>
              </>
            ) : (
              <div className="scroll">
                {page === "Explore" ? (
                  <Explore
                    add={(id) => edit(id)}
                    busy={busy}
                    city={profile.city}
                    version={cart?.version}
                  />
                ) : (
                  <div className="history">
                    <h2>Your orders</h2>
                    {!orders.length && (
                      <p>No orders yet. Your first meal starts in Chat.</p>
                    )}
                    {orders.map((o) => (
                      <Tracker key={o.order_id} o={o} cancel={cancel} />
                    ))}
                  </div>
                )}
              </div>
            )}
          </section>
          <div className="rail">
            {basket}
            {guest && (
              <button className="signin" onClick={() => open("login")}>
                Sign in to keep your order history <ChevronRight />
              </button>
            )}
          </div>
        </main>
      )}
      {profile && join && showJoin && !modal && (
        <div className="shade">
          <section className="modal" role="dialog" aria-modal="true">
            <button className="close" onClick={() => show(false)}>
              <X />
            </button>
            <Join code={join} close={closeJoin} />
          </section>
        </div>
      )}
      {profile && join && !showJoin && !modal && (
        <button className="toast" onClick={() => show(true)}>
          Return to group order
        </button>
      )}
      {profile && modal && (
        <div
          className="shade"
          onMouseDown={(e) => {
            if (e.target === e.currentTarget) open("");
          }}
        >
          <section className="modal" role="dialog" aria-modal="true">
            <button
              className="close"
              aria-label="Close"
              onClick={() => open("")}
            >
              <X />
            </button>
            {modal === "cart" ? basket : account}
          </section>
        </div>
      )}
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
