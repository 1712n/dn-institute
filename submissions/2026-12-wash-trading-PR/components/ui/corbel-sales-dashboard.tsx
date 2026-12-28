"use client";
/**
 * Corbel — Sales Analytics Dashboard, a free piece by Code and Chill.
 * Full Corbel app, every page: https://codeandchill.store/templates/corbel?utm_source=21st&utm_medium=code
 */

import {
  useCallback,
  useEffect,
  useId,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type ButtonHTMLAttributes,
  type CSSProperties,
  type FormEvent,
  type KeyboardEvent as ReactKeyboardEvent,
  type ReactNode,
  type RefObject,
} from "react";
import {
  AnimatePresence,
  MotionConfig,
  animate,
  motion,
  useMotionValue,
  useMotionValueEvent,
  useReducedMotion,
  useTransform,
} from "motion/react";
import {
  ArrowRight,
  ArrowUp,
  Bell,
  ChartColumn,
  Check,
  ChevronDown,
  CircleHelp,
  Clock,
  Download,
  Globe,
  Info,
  Kanban,
  LayoutGrid,
  Lock,
  Mail,
  MessageSquare,
  MessageSquareHeart,
  Moon,
  MoreHorizontal,
  Package,
  Plug,
  Plus,
  Search,
  Settings,
  ShoppingCart,
  Store,
  Sun,
  TriangleAlert,
  Users,
  X,
  Zap,
  type LucideIcon,
} from "lucide-react";

/* =========================================================================
   Corbel: a sales dashboard for a shop that sells online and in store.
   Working views in one component: the Dashboard (count-ups, the sales
   gauge, monthly bars with a travelling lens, a visits heatmap and a donut)
   and Orders (a status-filtered queue with a fulfilment sheet). Settings
   works too (profile, appearance,
   store, notifications, team). Every other page of the template sits in
   the nav as a preview of what it holds. Light and dark, four palettes.
   ========================================================================= */

export type CorbelPalette = "mono" | "pastel" | "ocean" | "sage";
export type CorbelTheme = "light" | "dark";

export interface CorbelDashboardProps {
  /** Shop name in the top bar. */
  storeName?: string;
  /** The signed-in owner; initials are taken from it. */
  ownerName?: string;
  /** Starting colour palette: black and white (the default), pastel, ocean or sage. Settings changes it afterwards. */
  palette?: CorbelPalette;
  /** Starting theme; the dock button and Settings switch it afterwards. */
  theme?: CorbelTheme;
  className?: string;
}

/* ── motion vocabulary: things arrive fast and settle long ─────────────── */
const EXPO: [number, number, number, number] = [0.16, 1, 0.3, 1];
const IN_OUT: [number, number, number, number] = [0.65, 0, 0.35, 1];
/* calm: no overshoot anywhere */
const BACK: [number, number, number, number] = [0.22, 1, 0.36, 1];

/* ── formatters ─────────────────────────────────────────────────────────── */
const money = (n: number) => `$${Math.round(n).toLocaleString("en-US")}`;
const money2 = (n: number) => `$${n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
const moneyK = (n: number) => `$${(n / 1000).toFixed(1)}k`;
const num = (n: number) => Math.round(n).toLocaleString("en-US");
const pct = (n: number, d = 0) => `${(n * 100).toFixed(d)}%`;
const initialsOf = (name: string) =>
  name.replace(/&/g, "").split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w.charAt(0).toUpperCase()).join("");
function relTime(min: number) {
  if (min < 1) return "just now";
  if (min < 60) return `${Math.round(min)} min ago`;
  if (min < 1440) return `${Math.round(min / 60)} h ago`;
  const d = Math.round(min / 1440);
  return d === 1 ? "yesterday" : `${d} days ago`;
}
/* the dashboard is pinned to one day, so every figure and date agrees */

/* ── the numbers behind the dashboard ───────────────────────────────────── */
type Scope = "all" | "online" | "store";
const SCOPES: { id: Scope; label: string }[] = [
  { id: "all", label: "Overview" },
  { id: "online", label: "Online" },
  { id: "store", label: "In store" },
];
const YEAR = 2026;
const MONTH = 9;
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const REV: Record<"online" | "store", Record<"cur" | "prev", number[]>> = {
  online: {
    cur: [11.2, 13.4, 16.8, 14.1, 18.9, 25.4, 21.7, 19.6, 23.8, 26.1, 27.5, 31.2],
    prev: [8.4, 9.9, 12.1, 11.6, 14.2, 18.8, 16.4, 15.1, 17.9, 18.6, 21.3, 26.8],
  },
  store: {
    cur: [7.6, 8.1, 9.4, 9.9, 10.2, 13.1, 12.6, 11.8, 12.9, 13.4, 14.8, 18.6],
    prev: [6.9, 7.2, 8.8, 8.1, 9.6, 11.4, 10.9, 10.3, 11.2, 11.9, 13.6, 17.4],
  },
};
function revenue(scope: Scope, year: "cur" | "prev"): number[] {
  if (scope !== "all") return REV[scope][year].slice();
  return REV.online[year].map((v, i) => +(v + (REV.store[year][i] ?? 0)).toFixed(1));
}
function axisMax(s: Scope) {
  const top = Math.max(...revenue(s, "cur"), ...revenue(s, "prev")) * 1.04;
  const step = [5, 10, 15, 20, 25, 30].find((st) => st * 4 >= top) ?? 30;
  return step * 4;
}
const AOV: Record<Scope, number> = { all: 71, online: 64, store: 86 };
const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const DAYPARTS = ["12 AM – 8 AM", "8 AM – 12 PM", "12 PM – 4 PM", "4 PM – 12 AM"];
const DAYPART_SHORT = ["12–8a", "8a–12p", "12–4p", "4p–12a"];
const HEAT: Record<"online" | "store", number[][]> = {
  online: [
    [1800, 1650, 1720, 1900, 2100, 2600, 2400],
    [5200, 4800, 5600, 5100, 4700, 6900, 7400],
    [6100, 5900, 6400, 7200, 6600, 8800, 9100],
    [8900, 8200, 9600, 9100, 7700, 6400, 8300],
  ],
  store: [
    [0, 0, 0, 0, 0, 0, 0],
    [620, 540, 600, 680, 820, 1900, 1500],
    [980, 910, 1040, 1150, 1380, 2600, 2200],
    [740, 690, 810, 880, 1240, 1500, 900],
  ],
};
const heat = (s: Scope) => (s !== "all" ? HEAT[s] : HEAT.online.map((r, i) => r.map((v, j) => v + (HEAT.store[i]?.[j] ?? 0))));
interface Split { label: string; value: number }
function visitSplit(s: Scope): { total: number; delta: number; label: string; parts: Split[] } {
  if (s === "store")
    return { total: 52460, delta: 0.031, label: "Store footfall", parts: [{ label: "Walk-in", value: 37250 }, { label: "Click & collect", value: 11020 }, { label: "Appointments", value: 4190 }] };
  if (s === "online")
    return { total: 162400, delta: 0.112, label: "Website visits", parts: [{ label: "Mobile", value: 103940 }, { label: "Desktop", value: 47100 }, { label: "Tablet", value: 11360 }] };
  return { total: 214860, delta: 0.085, label: "Total visits", parts: [{ label: "Website", value: 162400 }, { label: "In store", value: 41440 }, { label: "Click & collect", value: 11020 }] };
}
const KPI: Record<Scope, { active: number; activeD: number; units: number; unitsD: number; conv: number; convD: number; score: number; scoreD: number; note: [string, string] }> = {
  all: { active: 48320, activeD: 0.142, units: 3842, unitsD: 0.064, conv: 0.048, convD: -0.002, score: 86, scoreD: 3, note: ["Ahead of plan", "Both channels beat last month. Online did most of the lifting."] },
  online: { active: 31140, activeD: 0.186, units: 2316, unitsD: 0.098, conv: 0.039, convD: -0.004, score: 91, scoreD: 6, note: ["Online is carrying the quarter", "Mobile checkout is converting better since the new payment page."] },
  store: { active: 17180, activeD: 0.071, units: 1526, unitsD: 0.022, conv: 0.074, convD: 0.008, score: 74, scoreD: -2, note: ["Shops slightly behind plan", "Weekday footfall dipped at Harbor. Weekends are still strong."] },
};
const UNIT_TARGET: Record<Scope, number> = { all: 5000, online: 3000, store: 2000 };
const EQ: Record<Scope, number[]> = {
  all: [0.42, 0.55, 0.5, 0.68, 0.61, 0.74, 0.58, 0.82, 0.7, 0.9],
  online: [0.35, 0.48, 0.44, 0.6, 0.56, 0.66, 0.5, 0.7, 0.62, 0.78],
  store: [0.6, 0.72, 0.66, 0.8, 0.7, 0.88, 0.76, 0.9, 0.84, 1],
};
const fillY = (v: number, max: number) => (1 - Math.min(1, v / max)) * 100;

/* ── orders ─────────────────────────────────────────────────────────────── */
type Channel = "online" | "store";
type OrderStatus = "pending" | "paid" | "packed" | "shipped" | "delivered";
const FLOW: OrderStatus[] = ["pending", "paid", "packed", "shipped", "delivered"];
const STATUS_LABEL: Record<OrderStatus, string> = { pending: "Pending", paid: "Paid", packed: "Packed", shipped: "Shipped", delivered: "Delivered" };
const STATUS_DOT: Record<OrderStatus, string> = { pending: "var(--cb-warn)", paid: "var(--cb-primary)", packed: "var(--cb-sea)", shipped: "var(--cb-primary)", delivered: "var(--cb-up)" };
const STAFF = ["Leo Tanaka", "Jonah Okafor"];
interface Line { name: string; qty: number; price: number; hue: number }
interface OrderEvent { status: OrderStatus; ago: number; by: string }
interface Order {
  id: string; customer: string; city: string; hue: number; channel: Channel; payment: string;
  status: OrderStatus; placed: number; lines: Line[]; address: string; history: OrderEvent[];
}
const PRODUCTS: Record<string, [number, number]> = {
  "Stoneware Mug, Fog": [24, 210], "Linen Tea Towels, set of 3": [32, 30], "Oak Serving Board": [58, 35],
  "Copper Watering Can": [74, 20], "Ceramic Planter, Sand": [38, 40], "Waffle Bath Towel": [42, 190],
  "Brass Desk Lamp": [129, 45], "Walnut Pen Tray": [36, 25], "Glass Carafe, 1 L": [28, 195],
  "Wool Throw, Moss": [118, 110], "Beeswax Candles, pair": [22, 48], "Cast Iron Skillet": [64, 230], "Pour-over Kettle": [89, 200],
};
const L = (name: string, qty: number): Line => ({ name, qty, price: PRODUCTS[name]?.[0] ?? 0, hue: PRODUCTS[name]?.[1] ?? 200 });
function seedOrder(id: string, customer: string, city: string, hue: number, placed: number, channel: Channel, payment: string, status: OrderStatus, lines: Line[], street: string): Order {
  const reach = FLOW.indexOf(status);
  const history: OrderEvent[] = FLOW.slice(0, reach + 1).map((s, i) => ({
    status: s,
    ago: Math.max(2, placed - i * (placed / (reach + 1.4))),
    by: i === 0 ? "Checkout" : i === 1 ? "Payment" : STAFF[(id.charCodeAt(id.length - 1) + i) % 2] ?? "Leo Tanaka",
  }));
  return { id, customer, city, hue, channel, payment, status, placed, lines, history, address: channel === "store" ? "Collected in store" : `${street}, ${city}` };
}
const SEED_ORDERS: Order[] = [
  seedOrder("#10482", "Sofia Bianchi", "Brooklyn, NY", 181, 22, "online", "Apple Pay", "pending", [L("Oak Serving Board", 1), L("Beeswax Candles, pair", 2)], "412 Willow St"),
  seedOrder("#10481", "Ravi Kapoor", "Phoenix, AZ", 60, 100, "online", "Card", "pending", [L("Stoneware Mug, Fog", 2)], "88 Cedar St"),
  seedOrder("#10480", "Hana Sato", "San Diego, CA", 350, 190, "online", "PayPal", "pending", [L("Wool Throw, Moss", 1)], "731 Maple St"),
  seedOrder("#10479", "Amara Okoye", "Austin, TX", 25, 300, "store", "Card", "paid", [L("Brass Desk Lamp", 1), L("Walnut Pen Tray", 1)], ""),
  seedOrder("#10478", "Wren & Field Café", "Denver, CO", 150, 420, "online", "Card", "packed", [L("Stoneware Mug, Fog", 24), L("Glass Carafe, 1 L", 12)], "19 Birch St"),
  seedOrder("#10477", "Theo Lindqvist", "Seattle, WA", 200, 560, "online", "Apple Pay", "paid", [L("Pour-over Kettle", 1)], "506 Alder St"),
  seedOrder("#10476", "Marcus Hale", "Chicago, IL", 215, 700, "store", "Cash", "delivered", [L("Cast Iron Skillet", 1), L("Linen Tea Towels, set of 3", 1)], ""),
  seedOrder("#10475", "Elena Marsh", "Portland, OR", 330, 900, "online", "Card", "shipped", [L("Wool Throw, Moss", 1), L("Beeswax Candles, pair", 1)], "240 Willow St"),
  seedOrder("#10474", "The Linen Room", "Charleston, SC", 209, 1150, "online", "Card", "shipped", [L("Waffle Bath Towel", 18)], "77 Maple St"),
  seedOrder("#10473", "Oliver Grant", "Boston, MA", 45, 1500, "store", "Card", "delivered", [L("Ceramic Planter, Sand", 2)], ""),
  seedOrder("#10472", "Kofi Mensah", "Atlanta, GA", 170, 1900, "online", "PayPal", "delivered", [L("Copper Watering Can", 1)], "903 Cedar St"),
  seedOrder("#10471", "Greta Novak", "Minneapolis, MN", 209, 2400, "store", "Apple Pay", "delivered", [L("Glass Carafe, 1 L", 1), L("Stoneware Mug, Fog", 2)], ""),
  seedOrder("#10470", "Ines Duarte", "Miami, FL", 10, 2900, "online", "Card", "packed", [L("Linen Tea Towels, set of 3", 1), L("Beeswax Candles, pair", 1)], "15 Alder St"),
  seedOrder("#10469", "Clara Jensen", "Madison, WI", 190, 3500, "store", "Card", "delivered", [L("Walnut Pen Tray", 1)], ""),
];
const subtotal = (o: Order) => o.lines.reduce((s, l) => s + l.qty * l.price, 0);
const shippingOf = (o: Order) => (o.channel === "store" || subtotal(o) > 75 ? 0 : 6.5);
const orderTotal = (o: Order) => subtotal(o) + shippingOf(o);
const itemsOf = (o: Order) => o.lines.reduce((s, l) => s + l.qty, 0);
const isOpen = (o: Order) => o.status === "pending" || o.status === "paid" || o.status === "packed";

interface Member { initials: string; name: string; hue: number }

/* ── notifications ──────────────────────────────────────────────────────── */
interface Notice { id: string; icon: LucideIcon; text: string; ago: number }
const NOTICES: Notice[] = [
  { id: "n1", icon: ShoppingCart, text: "New order #10482 from Sofia Bianchi", ago: 22 },
  { id: "n2", icon: MessageSquare, text: "Sofia Bianchi sent you a message", ago: 4 },
  { id: "n3", icon: TriangleAlert, text: "Enamel Colander is out of stock", ago: 180 },
  { id: "n4", icon: Package, text: "Wren & Field Café order is packed", ago: 300 },
];

/* =========================================================================
   Styles: tokens per palette and theme, the tiles, a few keyframes.
   ========================================================================= */
const STYLE = `
.cb{
  --cb-bg:#e6ecef;--cb-mesh-a:#bcd9f2;--cb-mesh-b:#bfe6d6;--cb-mesh-c:#f6cfc7;
  --cb-glass:rgba(255,255,255,.5);--cb-glass-2:rgba(255,255,255,.66);--cb-glass-3:rgba(255,255,255,.86);--cb-rim:rgba(255,255,255,.82);
  --cb-float:#fbfcfd;--cb-surface:#fbfcfd;--cb-surface-2:rgba(255,255,255,.55);
  --cb-well:rgba(20,32,42,.06);--cb-line:rgba(20,32,42,.09);--cb-line-2:rgba(20,32,42,.16);
  --cb-shadow:0 1px 0 rgba(255,255,255,.7) inset,0 24px 48px -30px rgba(28,60,82,.3);
  --cb-shadow-lift:0 1px 2px rgba(20,32,42,.05),0 14px 30px -16px rgba(28,60,82,.3);
  --cb-shadow-pop:0 24px 60px -18px rgba(20,40,56,.34),0 2px 6px rgba(20,40,56,.08);
  --cb-text:#14202a;--cb-muted:#4c5a65;--cb-faint:#5f6d78;
  --cb-primary:#2a6f9a;--cb-primary-2:#8ec3ea;--cb-primary-ink:#1d5578;--cb-primary-soft:#d6e8f5;
  --cb-pill:#14202a;--cb-on-pill:#f3f7f8;--cb-dock:#14202a;--cb-on-dock:#f3f7f8;
  --cb-sky:#a9d2f1;--cb-mint:#a7e1ca;--cb-coral:#f6b4a3;--cb-lemon:#f1e08f;
  --cb-ocean:#1f4d6a;--cb-oc-1:#a9d2f1;--cb-oc-2:#a7e1ca;--cb-oc-3:#f1e08f;--cb-sat:1;
  --cb-c1:#2a6f9a;--cb-c2:#8ec3ea;--cb-c3:#2f9a7e;--cb-c4:#df7659;--cb-c5:#cf9426;
  --cb-hatch:rgba(42,111,154,.22);--cb-hatch-bg:rgba(42,111,154,.05);
  --cb-heat-0:#e3ebef;--cb-heat-1:#cbe1f0;--cb-heat-2:#98c5e5;--cb-heat-3:#5a9bc8;--cb-heat-4:#2a6f9a;
  --cb-up:#22735c;--cb-up-soft:#d5eee4;--cb-down:#b1412a;--cb-down-soft:#f8e1da;
  --cb-warn:#85580a;--cb-warn-soft:#f5ead2;--cb-sea:#1b6e78;--cb-sea-soft:#d3ecee;
  --background:var(--cb-bg);--foreground:var(--cb-text);--muted-foreground:var(--cb-muted);--border:var(--cb-line);--card:var(--cb-float);
  color-scheme:light;color:var(--cb-text);background:var(--cb-bg);
  font-family:'Urbanist','Avenir Next','Avenir','Segoe UI Variable Display','Segoe UI','Helvetica Neue',ui-sans-serif,system-ui,-apple-system,sans-serif;
  font-size:14px;font-weight:500;line-height:1.45;font-variant-numeric:tabular-nums;-webkit-font-smoothing:antialiased;
}
.cb[data-theme="dark"]{
  --cb-bg:#0c1216;--cb-mesh-a:rgba(70,140,200,.32);--cb-mesh-b:rgba(46,160,128,.24);--cb-mesh-c:rgba(230,120,95,.15);
  --cb-glass:rgba(255,255,255,.05);--cb-glass-2:rgba(255,255,255,.085);--cb-glass-3:#1d272e;--cb-rim:rgba(255,255,255,.075);
  --cb-float:#1a242b;--cb-surface:#172129;--cb-surface-2:rgba(255,255,255,.06);
  --cb-well:rgba(255,255,255,.065);--cb-line:rgba(255,255,255,.085);--cb-line-2:rgba(255,255,255,.16);
  --cb-shadow:0 1px 0 rgba(255,255,255,.05) inset,0 24px 48px -30px rgba(0,0,0,.7);
  --cb-shadow-lift:0 1px 2px rgba(0,0,0,.3),0 14px 32px -16px rgba(0,0,0,.75);
  --cb-shadow-pop:0 24px 60px -18px rgba(0,0,0,.7),0 0 0 1px rgba(255,255,255,.08);
  --cb-text:#e8eef1;--cb-muted:#a7b3bb;--cb-faint:#8d9aa3;
  --cb-primary:#79b6e3;--cb-primary-2:#a9d2f1;--cb-primary-ink:#a9d2f1;--cb-primary-soft:rgba(121,182,227,.15);
  --cb-pill:#e8eef1;--cb-on-pill:#0f171c;--cb-dock:rgba(255,255,255,.08);--cb-on-dock:#e8eef1;--cb-ocean:#24597a;
  --cb-c1:#79b6e3;--cb-c2:#b8daf3;--cb-c3:#5fcaa8;--cb-c4:#f09a82;--cb-c5:#e7b552;
  --cb-hatch:rgba(140,195,235,.26);--cb-hatch-bg:rgba(140,195,235,.06);
  --cb-heat-0:#172128;--cb-heat-1:#1d3a50;--cb-heat-2:#27597b;--cb-heat-3:#3e83b4;--cb-heat-4:#8ec3ea;
  --cb-up:#6fd3b0;--cb-up-soft:rgba(111,211,176,.13);--cb-down:#f2937c;--cb-down-soft:rgba(242,147,124,.13);
  --cb-warn:#e8bd62;--cb-warn-soft:rgba(232,189,98,.13);--cb-sea:#6ccbd3;--cb-sea-soft:rgba(108,203,211,.13);
  color-scheme:dark;
}
.cb[data-palette="mono"]{
  --cb-bg:#efefed;--cb-mesh-a:#e1e1de;--cb-mesh-b:#f9f9f7;--cb-mesh-c:#e6e6e3;
  --cb-glass:rgba(255,255,255,.64);--cb-glass-2:rgba(255,255,255,.78);--cb-glass-3:rgba(255,255,255,.94);--cb-rim:rgba(255,255,255,.92);
  --cb-float:#fcfcfb;--cb-surface:#fcfcfb;
  --cb-well:rgba(17,17,17,.06);--cb-line:rgba(17,17,17,.09);--cb-line-2:rgba(17,17,17,.17);
  --cb-shadow:0 1px 0 rgba(255,255,255,.8) inset,0 22px 44px -30px rgba(0,0,0,.22);
  --cb-text:#121212;--cb-muted:#4f4f4c;--cb-faint:#636360;
  --cb-primary:#121212;--cb-primary-2:#a3a39e;--cb-primary-ink:#121212;--cb-primary-soft:#e4e4e1;
  --cb-pill:#121212;--cb-on-pill:#f6f6f4;--cb-dock:#121212;--cb-on-dock:#f6f6f4;
  --cb-sky:#121212;--cb-mint:#ffffff;--cb-lemon:#e2e2de;--cb-coral:#d2d2cd;
  --cb-ocean:#121212;--cb-oc-1:#ffffff;--cb-oc-2:#8e8e89;--cb-oc-3:#cfcfca;
  --cb-c1:#121212;--cb-c2:#b4b4af;--cb-c3:#6a6a66;--cb-c4:#8e8e89;--cb-c5:#c8c8c3;
  --cb-hatch:rgba(0,0,0,.16);--cb-hatch-bg:rgba(0,0,0,.035);
  --cb-heat-0:#e8e8e5;--cb-heat-1:#d0d0cc;--cb-heat-2:#a6a6a1;--cb-heat-3:#696965;--cb-heat-4:#121212;
  --cb-sea:#3f3f3c;--cb-sea-soft:#e4e4e1;--cb-sat:0;
}
.cb[data-palette="mono"][data-theme="dark"]{
  --cb-bg:#0b0b0b;--cb-mesh-a:rgba(255,255,255,.05);--cb-mesh-b:rgba(255,255,255,.025);--cb-mesh-c:rgba(255,255,255,.035);
  --cb-glass:rgba(255,255,255,.045);--cb-glass-2:rgba(255,255,255,.08);--cb-glass-3:#202020;--cb-rim:rgba(255,255,255,.075);
  --cb-float:#1a1a1a;--cb-surface:#161616;
  --cb-well:rgba(255,255,255,.065);--cb-line:rgba(255,255,255,.085);--cb-line-2:rgba(255,255,255,.16);
  --cb-shadow:0 1px 0 rgba(255,255,255,.05) inset,0 24px 48px -30px rgba(0,0,0,.8);
  --cb-text:#ededeb;--cb-muted:#a9a9a5;--cb-faint:#8e8e8a;
  --cb-primary:#ededeb;--cb-primary-2:#6c6c68;--cb-primary-ink:#ffffff;--cb-primary-soft:rgba(255,255,255,.1);
  --cb-pill:#ededeb;--cb-on-pill:#111111;--cb-dock:rgba(255,255,255,.08);--cb-on-dock:#ededeb;
  --cb-sky:#f0f0ee;--cb-mint:#d6d6d2;--cb-lemon:#c2c2bd;--cb-coral:#ababa6;--cb-ocean:#222222;
  --cb-c1:#ededeb;--cb-c2:#6c6c68;--cb-c3:#a9a9a5;--cb-c4:#8e8e8a;--cb-c5:#c4c4bf;
  --cb-hatch:rgba(255,255,255,.2);--cb-hatch-bg:rgba(255,255,255,.04);
  --cb-heat-0:#1a1a1a;--cb-heat-1:#2e2e2e;--cb-heat-2:#4c4c4a;--cb-heat-3:#8a8a86;--cb-heat-4:#ededeb;
  --cb-sea:#c4c4bf;--cb-sea-soft:rgba(255,255,255,.1);
}
.cb[data-palette="ocean"]{
  --cb-bg:#e4ebf0;--cb-mesh-a:#b4d3ef;--cb-mesh-b:#b6e2e6;--cb-mesh-c:#cfe0f3;
  --cb-sky:#9fcbef;--cb-mint:#9fdce0;--cb-lemon:#cfe3f5;--cb-coral:#8fc6d6;
  --cb-ocean:#173f5f;--cb-oc-1:#9fcbef;--cb-oc-2:#9fdce0;--cb-oc-3:#ffffff;
}
.cb[data-palette="ocean"][data-theme="dark"]{
  --cb-bg:#0a1118;--cb-mesh-a:rgba(60,130,200,.34);--cb-mesh-b:rgba(40,160,170,.24);--cb-mesh-c:rgba(90,140,210,.16);
  --cb-ocean:#1e4c70;
}
.cb[data-palette="sage"]{
  --cb-bg:#e9ebe4;--cb-mesh-a:#cfe3c8;--cb-mesh-b:#e6e2c6;--cb-mesh-c:#c9e2d6;
  --cb-primary:#2f6b4f;--cb-primary-2:#9ccdb2;--cb-primary-ink:#245640;--cb-primary-soft:#dcede3;
  --cb-sky:#bfe0c4;--cb-mint:#a9dcc6;--cb-lemon:#ece2a8;--cb-coral:#e9c9a7;
  --cb-ocean:#234a3a;--cb-oc-1:#bfe0c4;--cb-oc-2:#ece2a8;--cb-oc-3:#ffffff;
  --cb-c1:#2f6b4f;--cb-c2:#9ccdb2;--cb-c3:#5c9a3e;--cb-c4:#d0864f;--cb-c5:#c79a2a;
  --cb-hatch:rgba(47,107,79,.22);--cb-hatch-bg:rgba(47,107,79,.05);
  --cb-heat-0:#e5ebe3;--cb-heat-1:#cfe5d6;--cb-heat-2:#9fcbb0;--cb-heat-3:#5f9e7c;--cb-heat-4:#2f6b4f;
}
.cb[data-palette="sage"][data-theme="dark"]{
  --cb-bg:#0c120f;--cb-mesh-a:rgba(80,160,110,.28);--cb-mesh-b:rgba(200,180,90,.14);--cb-mesh-c:rgba(60,150,130,.2);
  --cb-primary:#8fd1ad;--cb-primary-2:#b9e3c8;--cb-primary-ink:#b9e3c8;--cb-primary-soft:rgba(143,209,173,.15);--cb-ocean:#2a5845;
  --cb-c1:#8fd1ad;--cb-c2:#c9e8d3;--cb-c3:#a6d36f;--cb-c4:#f0a576;--cb-c5:#e7c159;
  --cb-hatch:rgba(150,215,175,.26);--cb-hatch-bg:rgba(150,215,175,.06);
  --cb-heat-0:#151d18;--cb-heat-1:#1d3a2b;--cb-heat-2:#295c43;--cb-heat-3:#3f8d64;--cb-heat-4:#8fd1ad;
}
@layer components{
.cb *,.cb *::before,.cb *::after{box-sizing:border-box}
.cb button{cursor:pointer}
.cb :focus-visible{outline:2px solid var(--cb-text);outline-offset:2px}
.cb ::selection{background:var(--cb-sky);color:#14202a}
.cb-muted{color:var(--cb-muted)}.cb-faint{color:var(--cb-faint)}
.cb-pane{position:relative;min-width:0;border-radius:22px;background:var(--cb-glass);box-shadow:inset 0 0 0 1px var(--cb-rim),var(--cb-shadow)}
.cb-float{background:var(--cb-float);box-shadow:var(--cb-shadow-pop),inset 0 0 0 1px var(--cb-line)}
.cb-well{background:var(--cb-well)}
.cb-btn{display:inline-flex;align-items:center;justify-content:center;gap:7px;height:40px;padding:0 16px;border-radius:999px;background:var(--cb-glass-2);box-shadow:inset 0 0 0 1px var(--cb-line-2);font-weight:600;font-size:13.5px;white-space:nowrap;transition:background-color .2s,color .2s}
.cb-btn:hover{background:var(--cb-glass-3)}
.cb-btn-ink{background:var(--cb-pill);color:var(--cb-on-pill);box-shadow:none}
.cb-btn-ink:hover{background:color-mix(in srgb,var(--cb-pill) 84%,var(--cb-primary))}
.cb-btn-ghost{background:transparent;box-shadow:none;color:var(--cb-muted)}
.cb-btn-ghost:hover{background:var(--cb-well);color:var(--cb-text)}
.cb-btn-sm{height:34px;padding:0 13px;font-size:12.5px}
.cb-input{width:100%;height:40px;padding:0 14px;border:0;border-radius:14px;background:var(--cb-glass-2);box-shadow:inset 0 0 0 1px var(--cb-line-2);color:var(--cb-text);font:inherit;transition:box-shadow .2s}
.cb-input::placeholder{color:var(--cb-faint)}
.cb-input:focus{outline:none;box-shadow:inset 0 0 0 1.5px var(--cb-text)}
.cb-av{display:inline-grid;place-items:center;flex:none;border-radius:50%;font-weight:700;letter-spacing:.02em;
  background:hsl(var(--h) calc(62% * var(--cb-sat)) 88%);color:hsl(var(--h) calc(45% * var(--cb-sat)) 24%)}
.cb[data-theme="dark"] .cb-av{background:hsl(var(--h) calc(32% * var(--cb-sat)) 28%);color:hsl(var(--h) calc(80% * var(--cb-sat)) 88%)}
.cb-thumb{display:inline-grid;place-items:center;flex:none;font-weight:700;
  background:hsl(var(--h) calc(52% * var(--cb-sat)) 85%);color:hsl(var(--h) calc(42% * var(--cb-sat)) 24%)}
.cb[data-theme="dark"] .cb-thumb{background:hsl(var(--h) calc(30% * var(--cb-sat)) 28%);color:hsl(var(--h) calc(75% * var(--cb-sat)) 88%)}
.cb-delta{display:inline-flex;align-items:center;gap:2px;height:20px;padding:0 7px 0 5px;border-radius:999px;background:var(--cb-up-soft);color:var(--cb-up);font-size:11px;font-weight:700}
.cb-delta.is-down{background:var(--cb-down-soft);color:var(--cb-down)}
.cb-delta.is-down svg{transform:rotate(180deg)}
/* solid tiles: a tile re-points the tokens its contents read */
.cb-tile{
  --cb-text:#14202a;--cb-muted:rgba(20,32,42,.76);--cb-faint:rgba(20,32,42,.7);
  --cb-well:rgba(20,32,42,.08);--cb-line:rgba(20,32,42,.12);--cb-line-2:rgba(20,32,42,.2);
  --cb-surface:rgba(255,255,255,.7);--cb-up:#1b5e4a;--cb-up-soft:rgba(255,255,255,.55);--cb-down:#8f3220;--cb-down-soft:rgba(255,255,255,.55);
  --cb-primary:#14202a;--cb-primary-ink:#14202a;--cb-c1:#14202a;--cb-c2:rgba(20,32,42,.32);--cb-c3:#14202a;--cb-rim:rgba(255,255,255,.4);
  color:var(--cb-text);border-radius:22px;
}
.cb-sky{background:var(--cb-sky)}.cb-mint{background:var(--cb-mint)}.cb-lemon{background:var(--cb-lemon)}.cb-coral{background:var(--cb-coral)}
.cb-ocean,.cb[data-palette="mono"]:not([data-theme="dark"]) .cb-sky{
  --cb-text:#f3f7f8;--cb-muted:rgba(243,247,248,.78);--cb-faint:rgba(243,247,248,.7);
  --cb-well:rgba(255,255,255,.12);--cb-line:rgba(255,255,255,.14);--cb-line-2:rgba(255,255,255,.24);
  --cb-surface:var(--cb-ocean);--cb-up:#8fe3c4;--cb-up-soft:rgba(143,227,196,.16);--cb-down:#ffb3a1;--cb-down-soft:rgba(255,179,161,.16);
  --cb-primary:#f3f7f8;--cb-primary-ink:#f3f7f8;--cb-c1:var(--cb-oc-1);--cb-c2:var(--cb-oc-2);--cb-c4:var(--cb-oc-3);--cb-rim:rgba(255,255,255,.1);
  color:var(--cb-text);
}
.cb-ocean{background:var(--cb-ocean);border-radius:22px}
.cb-hatch{background:repeating-linear-gradient(-45deg,var(--cb-hatch) 0 2px,transparent 2px 7px),var(--cb-hatch-bg)}
.cb-hatch-fc{border:1.5px dashed color-mix(in srgb,var(--cb-primary) 50%,transparent);background:repeating-linear-gradient(-45deg,color-mix(in srgb,var(--cb-hatch) 55%,transparent) 0 2px,transparent 2px 7px)}
.cb-lens{background:linear-gradient(180deg,var(--cb-primary-2),var(--cb-primary) 40%,var(--cb-primary-ink));box-shadow:inset 0 1px 0 rgba(255,255,255,.35)}
.cb-lens.is-fc{background:repeating-linear-gradient(-45deg,rgba(255,255,255,.28) 0 2px,transparent 2px 7px),linear-gradient(180deg,var(--cb-primary-2),var(--cb-primary))}
.cb-tip{background:var(--cb-pill);color:var(--cb-on-pill);box-shadow:var(--cb-shadow-pop)}
.cb-tip .is-up{color:#5ee6b4}.cb-tip .is-down{color:#ff9ea2}
.cb[data-theme="dark"] .cb-tip .is-up{color:#08775a}.cb[data-theme="dark"] .cb-tip .is-down{color:#c22d34}
.cb-mesh i{position:absolute;border-radius:50%;filter:blur(60px);opacity:.95}
.cb-mesh i:nth-child(1){width:62vmax;height:62vmax;left:-18vmax;top:-24vmax;background:radial-gradient(closest-side,var(--cb-mesh-a),transparent);animation:cb-drift-a 26s ease-in-out infinite alternate}
.cb-mesh i:nth-child(2){width:70vmax;height:70vmax;right:-24vmax;bottom:-30vmax;background:radial-gradient(closest-side,var(--cb-mesh-b),transparent);animation:cb-drift-b 32s ease-in-out infinite alternate}
.cb-mesh i:nth-child(3){width:46vmax;height:46vmax;right:8vmax;top:-16vmax;background:radial-gradient(closest-side,var(--cb-mesh-c),transparent);animation:cb-drift-c 22s ease-in-out infinite alternate}
@keyframes cb-drift-a{to{transform:translate3d(8vmax,6vmax,0) scale(1.08)}}
@keyframes cb-drift-b{to{transform:translate3d(-7vmax,-5vmax,0) scale(1.1)}}
@keyframes cb-drift-c{to{transform:translate3d(-6vmax,7vmax,0) scale(.92)}}
.cb-ping::after{content:'';position:absolute;inset:-4px;border-radius:50%;border:1.5px solid currentColor;opacity:0;animation:cb-ping 2.2s cubic-bezier(.2,.6,.3,1) infinite}
@keyframes cb-ping{0%{transform:scale(.4);opacity:.9}80%,100%{transform:scale(1.5);opacity:0}}
.cb-dock-btn{position:relative;display:grid;place-items:center;width:44px;height:44px;border-radius:50%;opacity:.74;transition:opacity .2s,background-color .2s}
.cb-dock-btn:hover,.cb-dock-btn:focus-visible,.cb-dock-btn[aria-current="page"],.cb-dock-btn[aria-expanded="true"]{opacity:1;background:rgba(255,255,255,.13)}
.cb-dock-btn:focus-visible{outline-color:var(--cb-on-dock)}
.cb-dock-btn[aria-current="page"]::after{content:'';position:absolute;right:3px;top:50%;width:5px;height:5px;margin-top:-2.5px;border-radius:50%;background:var(--cb-mint)}
.cb[data-palette="mono"]:not([data-theme="dark"]) .cb-dock-btn[aria-current="page"]::after{background:#fff}
.cb-tipr{position:absolute;left:calc(100% + 14px);top:50%;translate:0 -50%;padding:6px 10px;border-radius:10px;background:var(--cb-float);color:var(--cb-text);box-shadow:var(--cb-shadow-pop);font-size:12.5px;font-weight:600;white-space:nowrap;pointer-events:none;opacity:0;transition:opacity .18s}
.cb-dock-btn:hover .cb-tipr,.cb-dock-btn:focus-visible .cb-tipr{opacity:1}
@media (max-width:1023.98px){
  .cb-dock-btn[aria-current="page"]::after{right:auto;left:50%;top:auto;bottom:3px;margin:0 0 0 -2.5px}
  .cb-tipr{display:none}
}
.cb-scroll{scrollbar-width:thin;scrollbar-color:var(--cb-line-2) transparent}
.cb-noscroll{scrollbar-width:none}.cb-noscroll::-webkit-scrollbar{display:none}
.cb-fade-x{-webkit-mask-image:linear-gradient(90deg,transparent,#000 14px,#000 calc(100% - 14px),transparent);mask-image:linear-gradient(90deg,transparent,#000 14px,#000 calc(100% - 14px),transparent)}
.cb-row{transition:background-color .15s}
.cb-row:hover{background:var(--cb-surface-2)}
/* full-template pages: the info card and the page's skeleton side by side on xl */
.cb-locked{display:grid;gap:14px;grid-template-columns:minmax(0,1fr)}
@media (min-width:1280px){.cb-locked{grid-template-columns:minmax(320px,1fr) minmax(0,2fr);flex:1;min-height:560px;gap:18px}}
.cb-callout{color:#f3f7f8;background:radial-gradient(110% 130% at 100% 0%,color-mix(in srgb,var(--cb-primary-2) 34%,transparent),transparent 58%),linear-gradient(140deg,var(--cb-ocean),color-mix(in srgb,var(--cb-ocean) 58%,#000))}
.cb[data-palette="mono"][data-theme="dark"] .cb-callout{background:radial-gradient(110% 130% at 100% 0%,rgba(255,255,255,.12),transparent 58%),linear-gradient(140deg,#2a2a2a,#111)}
.cb-sk{--cb-glass-2:color-mix(in srgb,var(--cb-float) 88%,transparent)}
.cb-dock-btn[data-on="true"]{opacity:1;background:rgba(255,255,255,.13)}
.cb-dock-btn[data-on="true"]::after{content:'';position:absolute;left:50%;bottom:3px;width:5px;height:5px;margin-left:-2.5px;border-radius:50%;background:var(--cb-mint)}
.cb[data-palette="mono"]:not([data-theme="dark"]) .cb-dock-btn[data-on="true"]::after{background:#fff}
@media (prefers-reduced-motion:reduce){.cb-mesh i,.cb-ping::after{animation:none}}
}
::view-transition-old(root),::view-transition-new(root){animation:none;mix-blend-mode:normal}
`;

/* =========================================================================
   Small pieces
   ========================================================================= */
function Logo({ className = "" }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={className} aria-hidden="true">
      <path d="M4.5 3.5h15v4.2h-4.6v4.4h-4.4v4.4H6.6v4h-2.1z" fill="currentColor" />
    </svg>
  );
}

function Avatar({ m, size = 36, ring = false }: { m: Member; size?: number; ring?: boolean }) {
  return (
    <span
      className="cb-av"
      style={{ ["--h" as string]: String(m.hue), width: size, height: size, fontSize: size <= 28 ? 11 : 12, boxShadow: ring ? "0 0 0 2px var(--cb-bg)" : undefined } as CSSProperties}
      aria-hidden="true"
    >
      {m.initials}
    </span>
  );
}

/** A figure that counts to its value, through a formatter, from where it is. */
function Count({ value, format, duration = 1.2, delay = 0, className }: { value: number; format: (n: number) => string; duration?: number; delay?: number; className?: string }) {
  const reduce = useReducedMotion();
  const mv = useMotionValue(0);
  const text = useTransform(mv, (v) => format(v));
  useEffect(() => {
    if (reduce) { mv.set(value); return; }
    const c = animate(mv, value, { duration, delay, ease: [0.33, 1, 0.68, 1] });
    return () => c.stop();
  }, [value, duration, delay, reduce, mv]);
  return <motion.span className={className}>{text}</motion.span>;
}

function Delta({ v, points = false }: { v: number; points?: boolean }) {
  const down = v < 0;
  const txt = points ? `${Math.abs(v * 100).toFixed(1)} pt` : `${Math.abs(v * 100).toFixed(1)}%`;
  return (
    <span className={`cb-delta ${down ? "is-down" : ""}`}>
      <ArrowUp size={12} strokeWidth={2.4} aria-hidden="true" />
      <span className="sr-only">{down ? "down " : "up "}</span>
      {txt}
    </span>
  );
}

function InfoDot({ text }: { text: string }) {
  return (
    <span className="cb-faint inline-grid place-items-center rounded-full" tabIndex={0} role="note" aria-label={text} title={text}>
      <Info size={14} aria-hidden="true" />
    </span>
  );
}

/** Equal-column segmented control: the pill only ever moves on x. */
function Segmented<T extends string>({ items, value, onChange, label, small = false, tabs = false, counts }: {
  items: { id: T; label: string }[]; value: T; onChange: (v: T) => void; label: string; small?: boolean; tabs?: boolean; counts?: Partial<Record<T, number>>;
}) {
  const i = Math.max(0, items.findIndex((x) => x.id === value));
  const onKey = (e: ReactKeyboardEvent<HTMLDivElement>) => {
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
    e.preventDefault();
    const n = (i + (e.key === "ArrowRight" ? 1 : items.length - 1)) % items.length;
    const next = items[n];
    if (!next) return;
    onChange(next.id);
    const btn = e.currentTarget.querySelectorAll("button")[n];
    btn?.focus();
  };
  return (
    <div
      role={tabs ? "tablist" : "group"}
      aria-label={label}
      onKeyDown={onKey}
      className="cb-well relative inline-grid auto-cols-fr grid-flow-col rounded-full p-[3px]"
    >
      <span className="pointer-events-none absolute inset-y-[3px] left-[3px]" style={{ width: `calc((100% - 6px) / ${items.length})` }} aria-hidden="true">
        <motion.span
          className="block h-full rounded-full bg-[var(--cb-glass-3)] shadow-[0_2px_8px_rgba(20,40,56,.1)] [.cb[data-theme=dark]_&]:bg-white/15"
          initial={false}
          animate={{ x: `${i * 100}%` }}
          transition={{ duration: 0.5, ease: EXPO }}
        />
      </span>
      {items.map((it) => {
        const on = it.id === value;
        const n = counts?.[it.id];
        return (
          <button
            key={it.id}
            type="button"
            role={tabs ? "tab" : undefined}
            aria-selected={tabs ? on : undefined}
            aria-pressed={tabs ? undefined : on}
            tabIndex={tabs && !on ? -1 : 0}
            onClick={() => onChange(it.id)}
            className={`relative z-[1] inline-flex items-center justify-center gap-1.5 whitespace-nowrap rounded-full font-semibold transition-colors ${small ? "h-7 px-[11px] text-xs" : "h-8 px-3.5 text-[12.5px]"} ${on ? "" : "cb-muted hover:text-[var(--cb-text)]"}`}
          >
            {it.label}
            {n !== undefined && (
              <span className={`min-w-5 rounded-full px-1.5 text-center text-[11px] font-semibold leading-[18px] transition-colors ${on ? "bg-[var(--cb-primary-soft)] text-[var(--cb-primary-ink)]" : "cb-well cb-faint"}`}>{n}</span>
            )}
          </button>
        );
      })}
    </div>
  );
}

/** Tabs with a pill whose two edges travel on their own: it stretches toward
    the new tab, never scales, and the label turns light exactly at its edge. */
interface PillItem<T extends string> {
  id: T;
  label: string;
  count?: number;
  /** A page that lives only in the full template: a faint lock after the label. */
  locked?: boolean;
  /** Something drawn after the label, e.g. the More chevron. */
  trail?: ReactNode;
  /** Extra attributes for the button (aria-expanded on a menu trigger …). */
  attrs?: ButtonHTMLAttributes<HTMLButtonElement>;
  /** Replaces aria-current on this button (a menu trigger is not a page). */
  current?: boolean;
  /** Text for screen readers only, after the label. */
  sr?: string;
}

function PillTabs<T extends string>({ items, value, onSelect, label, variant }: {
  items: PillItem<T>[]; value: T | null; onSelect: (v: T) => void; label: string; variant: "ink" | "glass";
}) {
  const track = useRef<HTMLDivElement>(null);
  const l = useMotionValue(0);
  const r = useMotionValue(0);
  const t = useMotionValue(0);
  const b = useMotionValue(0);
  const op = useMotionValue(0);
  const clip = useTransform([l, r, t, b], ([a, c, d, e]) => `inset(${d}px ${c}px ${e}px ${a}px round 999px)`);
  const prev = useRef<[number, number] | null>(null);
  const reduce = useReducedMotion();
  const place = useCallback((animated: boolean) => {
    const box = track.current;
    if (!box) return;
    const el = value ? box.querySelector<HTMLElement>(`[data-tab="${value}"]`) : null;
    if (!el || !el.offsetWidth) { animate(op, 0, { duration: 0.2 }); prev.current = null; return; }
    const W = box.scrollWidth, H = box.offsetHeight;
    const L0 = el.offsetLeft, R0 = W - (el.offsetLeft + el.offsetWidth);
    t.set(el.offsetTop); b.set(H - (el.offsetTop + el.offsetHeight));
    const p = prev.current;
    prev.current = [L0, R0];
    if (!animated || reduce || !p) { l.set(L0); r.set(R0); animate(op, 1, { duration: p || !animated ? 0 : 0.25 }); return; }
    animate(op, 1, { duration: 0.2 });
    const right = L0 > p[0];
    animate(l, L0, { duration: right ? 0.55 : 0.36, ease: right ? IN_OUT : [0.22, 1, 0.36, 1] });
    animate(r, R0, { duration: right ? 0.36 : 0.55, ease: right ? [0.22, 1, 0.36, 1] : IN_OUT });
  }, [value, reduce, l, r, t, b, op]);
  useLayoutEffect(() => { place(true); }, [place]);
  useEffect(() => {
    const box = track.current;
    if (!box) return;
    const ro = new ResizeObserver(() => place(false));
    ro.observe(box);
    return () => ro.disconnect();
  }, [place]);
  const ink = variant === "ink";
  const labelRow = (copy: boolean) =>
    items.map((it) => {
      const on = it.id === value;
      const inner = (
        <>
          {it.label}
          {it.count ? (
            <span className={`min-w-5 rounded-full px-1.5 text-center text-[11px] font-bold leading-4 ${copy ? (ink ? "bg-white/20 [.cb[data-theme=dark]_&]:bg-black/15" : "cb-well") : "cb-well"}`}>{it.count}</span>
          ) : null}
          {it.locked ? <Lock size={12} strokeWidth={2.2} aria-hidden="true" className="-ml-0.5 flex-none opacity-55" /> : null}
          {it.trail}
          {!copy && it.locked ? <span className="sr-only">, full template page</span> : null}
          {!copy && it.sr ? <span className="sr-only">{it.sr}</span> : null}
        </>
      );
      const cls = `inline-flex items-center gap-1.5 whitespace-nowrap rounded-full font-semibold ${ink ? "px-4 py-2.5 text-[13.5px]" : "px-[15px] py-2 text-[13.5px]"}`;
      return copy ? (
        <span key={it.id} className={cls}>{inner}</span>
      ) : (
        <button
          key={it.id}
          type="button"
          data-tab={it.id}
          aria-current={(it.current ?? on) ? "page" : undefined}
          {...it.attrs}
          onClick={() => onSelect(it.id)}
          className={`${cls} relative z-[1] transition-colors ${ink ? (on ? "" : "hover:bg-[var(--cb-well)]") : on ? "" : "cb-muted hover:text-[var(--cb-text)]"}`}
        >
          {inner}
        </button>
      );
    });
  return (
    <nav aria-label={label} className={`cb-noscroll min-w-0 max-w-full overflow-x-auto rounded-full ${ink ? "bg-[var(--cb-glass)] shadow-[inset_0_0_0_1px_var(--cb-rim)]" : "bg-[var(--cb-glass)] shadow-[inset_0_0_0_1px_var(--cb-rim),var(--cb-shadow)] backdrop-blur-md"}`}>
      <div ref={track} className="relative flex w-max gap-0.5 p-1">
        {labelRow(false)}
        <motion.span
          aria-hidden="true"
          className={`pointer-events-none absolute inset-0 z-[2] flex gap-0.5 p-1 ${ink ? "bg-[var(--cb-pill)] text-[var(--cb-on-pill)]" : "bg-[var(--cb-glass-3)] [.cb[data-theme=dark]_&]:bg-white/15"}`}
          style={{ clipPath: clip, opacity: op }}
        >
          {labelRow(true)}
        </motion.span>
      </div>
    </nav>
  );
}

/** Letters ride up out of a per-word mask. */
function RiseTitle({ text }: { text: string }) {
  const words = text.split(" ");
  let n = 0;
  return (
    <h1 aria-label={text} className="whitespace-nowrap text-[28px] font-semibold leading-[1.04] tracking-[-0.025em] lg:text-[clamp(28px,2.4vw,38px)]">
      {words.map((w, wi) => (
        <span key={`${text}-${wi}`} aria-hidden="true">
          <span className="inline-block overflow-hidden pb-[.08em] align-top -mb-[.08em]">
            {[...w].map((c, ci) => {
              const d = n++ * 0.02;
              return (
                <motion.span key={ci} className="inline-block" initial={{ y: "110%" }} animate={{ y: 0 }} transition={{ duration: 0.8, ease: EXPO, delay: d }}>
                  {c}
                </motion.span>
              );
            })}
          </span>
          {wi < words.length - 1 ? " " : null}
        </span>
      ))}
    </h1>
  );
}

/** Shoppers right now: an odometer, each digit a rolling strip. */
function Odometer({ value }: { value: number }) {
  const s = num(value);
  return (
    <span className="inline-flex h-[1.3em] overflow-hidden leading-[1.3]" aria-hidden="true">
      {[...s].map((ch, i) =>
        /\d/.test(ch) ? (
          <span key={s.length - i} className="inline-block h-[1.3em] w-[.6em] overflow-hidden text-center">
            <motion.span className="flex flex-col" initial={false} animate={{ y: `${-Number(ch) * 1.3}em` }} transition={{ duration: 0.9, ease: EXPO }}>
              {"0123456789".split("").map((d) => <span key={d} className="h-[1.3em]">{d}</span>)}
            </motion.span>
          </span>
        ) : (
          <span key={`s${s.length - i}`}>{ch}</span>
        ),
      )}
    </span>
  );
}

/** A card landing in reading order: up, a touch of scale, settle. */
function Land({ i = 0, className = "", children, as = "section", label }: { i?: number; className?: string; children: ReactNode; as?: "section" | "div"; label?: string }) {
  const Comp = as === "section" ? motion.section : motion.div;
  return (
    <Comp
      aria-label={label}
      className={className}
      initial={{ opacity: 0, y: 26, scale: 0.985 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={{ duration: 0.9, ease: EXPO, delay: 0.05 + i * 0.07 }}
    >
      {children}
    </Comp>
  );
}

function useSize<T extends HTMLElement>() {
  const ref = useRef<T>(null);
  const [size, setSize] = useState({ w: 0, h: 0 });
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => { if (e) setSize({ w: e.contentRect.width, h: e.contentRect.height }); });
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, size] as const;
}

/* =========================================================================
   Dashboard
   ========================================================================= */
function KpiTile({ i, tone, label, tip, value, format, delta, points, more, onMore, children }: {
  i: number; tone: "sky" | "mint" | "lemon" | "coral"; label: string; tip: string; value: number; format: (n: number) => string; delta: number; points?: boolean; more: string; onMore: () => void; children: ReactNode;
}) {
  return (
    <motion.article
      className={`cb-tile cb-${tone} grid min-w-0 gap-3 px-5 pb-4 pt-[18px] max-sm:gap-2 max-sm:p-3.5`}
      initial={{ opacity: 0, y: 14 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.6, ease: [0.22, 1, 0.36, 1], delay: 0.27 + i * 0.08 }}
      whileHover={{ y: -3, transition: { duration: 0.45, ease: [0.22, 1, 0.36, 1] } }}
    >
      <h2 className="cb-muted flex items-center gap-1.5 text-[12.5px] font-semibold">{label} <InfoDot text={tip} /></h2>
      <div className="flex items-end justify-between gap-3">
        <div className="grid min-w-0 gap-2">
          <p className="whitespace-nowrap text-[26px] font-semibold leading-[1.1] tracking-[-0.025em] max-sm:text-[22px]">
            <Count value={value} format={format} duration={1.3} delay={0.45} />
          </p>
          <p className="cb-faint flex flex-wrap items-center gap-1.5 text-[12.5px]"><Delta v={delta} points={points} /><span className="max-sm:hidden">vs last month</span></p>
        </div>
        <div className="flex h-11 w-[84px] flex-none items-end justify-end max-sm:hidden" aria-hidden="true">{children}</div>
      </div>
      <button type="button" onClick={onMore} className="cb-muted inline-flex w-full items-center gap-1.5 border-t border-dashed border-[var(--cb-line-2)] pt-2.5 text-left text-[12.5px] font-semibold underline decoration-[var(--cb-line-2)] underline-offset-[3px] hover:decoration-current max-sm:text-xs">
        {more}
      </button>
    </motion.article>
  );
}

function MiniBars({ values, delay }: { values: number[]; delay: number }) {
  const max = Math.max(...values);
  return (
    <span className="flex h-[42px] items-stretch gap-[5px]">
      {values.map((v, i) => (
        <span key={i} className="cb-well relative w-[13px] overflow-hidden rounded-[5px]">
          <motion.span
            className="absolute inset-0 rounded-[5px]"
            style={{ background: i === values.length - 1 ? "var(--cb-primary)" : "var(--cb-c2)" }}
            initial={{ y: "100%" }}
            animate={{ y: `${fillY(v * 0.92, max)}%` }}
            transition={{ duration: 1, ease: EXPO, delay: delay + i * 0.08 }}
          />
        </span>
      ))}
    </span>
  );
}

function Spark({ scope, delay }: { scope: Scope; delay: number }) {
  const id = useId().replace(/:/g, "");
  const r = revenue(scope, "cur");
  const pts = Array.from({ length: 8 }, (_, i) => r[(MONTH - 7 + i + 12) % 12] ?? 0);
  const lo = Math.min(...pts) * 0.9, hi = Math.max(...pts);
  const xy = pts.map((v, i) => [4 + i * (76 / 7), 34 - ((v - lo) / (hi - lo)) * 28] as const);
  const line = xy.map(([x, y], i) => `${i ? "L" : "M"}${x.toFixed(1)} ${y.toFixed(1)}`).join(" ");
  const end = xy[xy.length - 1] ?? [80, 20];
  return (
    <svg viewBox="0 0 84 40" className="h-10 w-[84px] overflow-visible" key={scope}>
      <defs>
        <linearGradient id={`${id}g`} x1="0" x2="0" y1="0" y2="1">
          <stop offset="0" style={{ stopColor: "var(--cb-c1)", stopOpacity: 0.28 }} />
          <stop offset="1" style={{ stopColor: "var(--cb-c1)", stopOpacity: 0 }} />
        </linearGradient>
      </defs>
      <motion.path d={`${line} L80 40 L4 40 Z`} fill={`url(#${id}g)`} initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.8, delay: delay + 0.6 }} />
      <motion.path d={line} fill="none" stroke="var(--cb-c1)" strokeWidth={2.2} strokeLinecap="round" strokeLinejoin="round" initial={{ pathLength: 0 }} animate={{ pathLength: 1 }} transition={{ duration: 1.3, ease: IN_OUT, delay }} />
      <motion.circle cx={end[0]} cy={end[1]} r={3.2} fill="var(--cb-surface)" stroke="var(--cb-c1)" strokeWidth={2.2} initial={{ scale: 0 }} animate={{ scale: 1 }} transition={{ duration: 0.5, ease: BACK, delay: delay + 1.15 }} />
    </svg>
  );
}

function MiniRing({ share, delay }: { share: number; delay: number }) {
  return (
    <span className="relative h-[46px] w-[46px]">
      <svg viewBox="0 0 44 44" className="h-full w-full -rotate-90">
        <circle cx="22" cy="22" r="17" fill="none" strokeWidth={5} stroke="var(--cb-well)" />
        <motion.circle cx="22" cy="22" r="17" fill="none" strokeWidth={5} stroke="var(--cb-c3)" strokeLinecap="round" initial={{ pathLength: 0 }} animate={{ pathLength: share }} transition={{ duration: 1.4, ease: IN_OUT, delay }} />
      </svg>
      <b className="absolute inset-0 grid place-items-center text-[11px] font-semibold"><Count value={share * 100} format={(n) => `${Math.round(n)}%`} duration={1.4} delay={delay} /></b>
    </span>
  );
}

function Equaliser({ values, delay }: { values: number[]; delay: number }) {
  return (
    <span className="flex h-[42px] items-stretch gap-[3px]">
      {values.map((v, i) => (
        <span key={i} className="cb-well relative w-[5px] overflow-hidden rounded-[3px]">
          <motion.span
            className="absolute inset-0 rounded-[3px]"
            style={{ background: i === values.length - 1 ? "var(--cb-primary)" : "var(--cb-c2)" }}
            initial={{ y: "100%" }}
            animate={{ y: `${fillY(v, 1)}%` }}
            transition={{ duration: 0.9, ease: EXPO, delay: delay + i * 0.04 }}
          />
        </span>
      ))}
    </span>
  );
}

const TICKS = 31;
const GAUGE_ARC = "M30 125 A90 90 0 0 1 210 125";
const TICK_LINES = Array.from({ length: TICKS }, (_, i) => {
  const a = Math.PI - (i / (TICKS - 1)) * Math.PI;
  const r1 = 104, r2 = i % 5 === 0 ? 113 : 109;
  return { x1: 120 + r1 * Math.cos(a), y1: 125 - r1 * Math.sin(a), x2: 120 + r2 * Math.cos(a), y2: 125 - r2 * Math.sin(a) };
});

/** One tweened value drives the arc, the knob, the ticks and the figure. */
function Gauge({ score, scoreD }: { score: number; scoreD: number }) {
  const id = useId().replace(/:/g, "");
  const reduce = useReducedMotion();
  const v = useMotionValue(0);
  const first = useRef(true);
  useEffect(() => {
    if (reduce) { v.set(score); return; }
    const c = animate(v, score, { duration: 1.7, delay: first.current ? 0.45 : 0, ease: IN_OUT });
    first.current = false;
    return () => c.stop();
  }, [score, reduce, v]);
  const len = useTransform(v, (x) => x / 100);
  const kx = useTransform(v, (x) => 120 + 90 * Math.cos(Math.PI - (x / 100) * Math.PI));
  const ky = useTransform(v, (x) => 125 - 90 * Math.sin(Math.PI - (x / 100) * Math.PI));
  const txt = useTransform(v, (x) => String(Math.round(x)));
  const [lit, setLit] = useState(-1);
  useMotionValueEvent(v, "change", (x) => {
    const n = x > 0.5 ? Math.round((x / 100) * (TICKS - 1)) : -1;
    setLit((p) => (p === n ? p : n));
  });
  return (
    <div className="relative mx-auto mt-0.5 w-full max-w-[290px]">
      <svg viewBox="0 0 240 136" className="block h-auto w-full overflow-visible" role="img" aria-label={`Sales score ${score} of 100`}>
        <defs>
          <linearGradient id={`${id}g`} x1="0" x2="1" y1="0" y2="0">
            <stop offset="0" style={{ stopColor: "var(--cb-c2)" }} />
            <stop offset=".55" style={{ stopColor: "var(--cb-c1)" }} />
            <stop offset="1" style={{ stopColor: "var(--cb-c4)" }} />
          </linearGradient>
        </defs>
        <g>
          {TICK_LINES.map((t, i) => (
            <line key={i} x1={t.x1} y1={t.y1} x2={t.x2} y2={t.y2} stroke="var(--cb-primary)" strokeWidth={2} strokeLinecap="round" style={{ opacity: i <= lit ? 0.85 : 0.14, transition: "opacity .25s" }} />
          ))}
        </g>
        <path d={GAUGE_ARC} fill="none" stroke="var(--cb-well)" strokeWidth={16} strokeLinecap="round" />
        <motion.path d={GAUGE_ARC} fill="none" stroke={`url(#${id}g)`} strokeWidth={16} strokeLinecap="round" style={{ pathLength: len }} />
        <motion.circle r={10} cx={kx} cy={ky} fill="var(--cb-surface)" stroke="var(--cb-primary)" strokeWidth={3} />
        <motion.circle r={4} cx={kx} cy={ky} fill="var(--cb-primary)" />
      </svg>
      <div className="absolute inset-x-0 bottom-0 grid justify-items-center gap-0.5">
        <p className="flex items-center gap-1.5">
          <motion.b className="text-[34px] font-semibold leading-none tracking-[-0.035em]">{txt}</motion.b>
          <span className={`cb-delta ${scoreD < 0 ? "is-down" : ""}`}><ArrowUp size={12} strokeWidth={2.4} aria-hidden="true" />{scoreD >= 0 ? "+" : "−"}{Math.abs(scoreD)}</span>
        </p>
        <small className="cb-faint text-xs">of 100 points</small>
      </div>
    </div>
  );
}

function RevenueChart({ scope }: { scope: Scope }) {
  const [year, setYear] = useState<"cur" | "prev">("cur");
  const [pinned, setPinned] = useState(MONTH);
  const [shown, setShown] = useState(MONTH);
  const [capKey, setCapKey] = useState(0);
  const [entered, setEntered] = useState(false);
  const [plotRef, plot] = useSize<HTMLDivElement>();
  const colsRef = useRef<HTMLDivElement>(null);
  const btns = useRef<(HTMLButtonElement | null)[]>([]);
  const reduce = useReducedMotion();
  useEffect(() => { const t = window.setTimeout(() => setEntered(true), reduce ? 0 : 1500); return () => window.clearTimeout(t); }, [reduce]);
  const data = revenue(scope, year), prev = revenue(scope, "prev"), cur = revenue(scope, "cur");
  const max = axisMax(scope);
  const isFc = (i: number) => year === "cur" && i > MONTH;
  const done = data.filter((_, i) => !isFc(i));
  const avg = done.reduce((a, b) => a + b, 0) / done.length;
  const total = done.reduce((a, b) => a + b, 0) * 1000;
  const yr = year === "cur" ? YEAR : YEAR - 1;
  const v = data[shown] ?? 0;
  const yoy = year === "cur" ? ((cur[shown] ?? 0) - (prev[shown] ?? 1)) / (prev[shown] ?? 1) : null;
  const H = plot.h || 238;
  const barTop = (H * fillY(v, max)) / 100;
  const tipY = Math.max(-10, barTop - 96 - 14);
  const nearest = (x: number) => {
    const box = colsRef.current?.getBoundingClientRect();
    if (!box || !box.width) return shown;
    return Math.max(0, Math.min(11, Math.floor(((x - box.left) / box.width) * 12)));
  };
  const onKey = (i: number) => (e: ReactKeyboardEvent<HTMLButtonElement>) => {
    const n = e.key === "ArrowRight" ? i + 1 : e.key === "ArrowLeft" ? i - 1 : e.key === "Home" ? 0 : e.key === "End" ? 11 : -1;
    if (n < 0 || n > 11) return;
    e.preventDefault();
    setPinned(n); setShown(n);
    btns.current[n]?.focus();
  };
  const glide = entered ? { duration: 0.55, ease: EXPO } : { duration: 0.7, ease: EXPO, delay: 1.5 };
  return (
    <>
      <header className="mb-3.5 flex min-h-8 flex-wrap items-center gap-x-2.5 gap-y-1">
        <h2 className="flex items-center gap-1.5 text-[15px] font-semibold">Revenue <InfoDot text={`Monthly revenue. November and December ${YEAR} are the forecast.`} /></h2>
        <span className="cb-faint text-[12.5px] max-sm:order-3 max-sm:w-full">{money(total)} {year === "cur" ? "so far this year" : `in ${YEAR - 1}`}</span>
        <div className="ml-auto">
          <Segmented small label="Year" items={[{ id: "prev", label: String(YEAR - 1) }, { id: "cur", label: String(YEAR) }]} value={year} onChange={(y) => setYear(y as "cur" | "prev")} />
        </div>
      </header>
      <div className="relative pb-7">
        <div ref={plotRef} className="relative h-[238px] max-sm:h-[210px]">
          {/* y axis: five dashed lines, labels count to the new scale */}
          <div className="absolute inset-0 flex flex-col justify-between" aria-hidden="true">
            {Array.from({ length: 5 }, (_, i) => (
              <div key={i} className="relative h-0 pl-11 max-sm:pl-[38px]">
                <motion.i className="block origin-left border-t border-dashed border-[var(--cb-line-2)]" initial={{ scaleX: 0 }} animate={{ scaleX: 1 }} transition={{ duration: 1.1, ease: EXPO, delay: 0.55 + i * 0.06 }} />
                <span className="cb-faint absolute left-0 -top-2 w-9 text-right text-[11px] max-sm:w-8">
                  <Count value={max * (1 - i / 4)} format={(n) => (n < 0.5 ? "$0" : `$${Math.round(n)}k`)} duration={0.9} />
                </span>
              </div>
            ))}
          </div>
          {/* the dashed average line */}
          <motion.div
            className="pointer-events-none absolute left-11 right-0 top-0 z-[2] h-0 border-t-[1.5px] border-dashed border-[var(--cb-c4)] max-sm:left-[38px]"
            initial={{ opacity: 0, y: H }}
            animate={{ opacity: 1, y: H * (1 - avg / max) }}
            transition={{ duration: 1, ease: EXPO, delay: entered ? 0.15 : 1.3 }}
            aria-hidden="true"
          >
            <span className="absolute -top-[21px] right-0 rounded-md bg-[var(--cb-sea-soft)] px-[7px] py-px text-[11px] font-semibold text-[var(--cb-sea)]">avg {moneyK(avg * 1000)}</span>
          </motion.div>
          <div
            ref={colsRef}
            role="group"
            aria-label={`Monthly revenue, ${yr}. Use the arrow keys to read each month.`}
            className="absolute inset-y-0 left-11 right-0 grid grid-cols-12 max-sm:left-[38px]"
            onPointerMove={(e) => { if (e.pointerType === "mouse") { const i = nearest(e.clientX); if (i !== shown) setShown(i); } }}
            onPointerLeave={(e) => { if (e.pointerType === "mouse") setShown(pinned); }}
            onClick={(e) => { const i = nearest(e.clientX); setPinned(i); setShown(i); setCapKey((k) => k + 1); }}
          >
            {/* the lens: one highlighted bar that glides between months */}
            <motion.div
              className="pointer-events-none absolute inset-y-0 left-0 z-[1] flex justify-center"
              style={{ width: "calc(100% / 12)" }}
              initial={{ x: "0%", opacity: 0 }}
              animate={{ x: `${shown * 100}%`, opacity: 1 }}
              transition={{ x: glide, opacity: { duration: 0.3, delay: entered ? 0 : 1.4 } }}
              aria-hidden="true"
            >
              <span className="relative h-full w-[min(30px,66%)] overflow-hidden rounded-full">
                <motion.span
                  className={`cb-lens absolute inset-0 rounded-full ${isFc(shown) ? "is-fc" : ""}`}
                  initial={{ y: "100%" }}
                  animate={{ y: `${fillY(v, max)}%` }}
                  transition={entered ? { duration: 0.6, ease: EXPO } : { duration: 0.8, ease: EXPO, delay: 1.5 }}
                >
                  <motion.span key={capKey} className="absolute left-1/2 top-[7px] -ml-[5px] h-2.5 w-2.5 rounded-full bg-white shadow-[0_0_0_4px_rgba(255,255,255,.3)]" initial={{ scale: capKey ? 1.8 : 1 }} animate={{ scale: 1 }} transition={{ duration: 0.6, ease: BACK }} />
                </motion.span>
              </span>
            </motion.div>
            {MONTHS.map((m, i) => (
              <button
                key={m}
                ref={(el) => { btns.current[i] = el; }}
                type="button"
                tabIndex={i === pinned ? 0 : -1}
                aria-label={`${m} ${yr}: ${moneyK((data[i] ?? 0) * 1000)}${isFc(i) ? " forecast" : ""}`}
                onFocus={() => setShown(i)}
                onBlur={() => setShown(pinned)}
                onKeyDown={onKey(i)}
                className="group relative flex h-full justify-center rounded-[10px] focus-visible:outline-offset-[-2px]"
              >
                <span className="relative h-full w-[min(30px,66%)] overflow-hidden rounded-full">
                  <motion.span
                    className={`absolute inset-0 rounded-full ${isFc(i) ? "cb-hatch-fc" : "cb-hatch"}`}
                    initial={{ y: "100%" }}
                    animate={{ y: `${fillY(data[i] ?? 0, max)}%` }}
                    transition={{ duration: entered ? 0.77 : 1.1, ease: EXPO, delay: (entered ? 0.05 : 0.55) + i * (entered ? 0.03 : 0.045) }}
                  />
                </span>
                <motion.span
                  className={`absolute -bottom-[25px] text-[11px] transition-colors ${i === shown ? "font-semibold" : "cb-faint"}`}
                  initial={{ opacity: 0, y: 6 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.5, delay: 0.5 + i * 0.03 }}
                >
                  {m}
                </motion.span>
              </button>
            ))}
            {/* the tooltip rides with the lens */}
            <motion.div
              className="pointer-events-none absolute left-0 top-0 z-[3]"
              style={{ width: "calc(100% / 12)" }}
              initial={{ x: "0%", y: tipY, opacity: 0, scale: 0.9 }}
              animate={{ x: `${shown * 100}%`, y: tipY, opacity: 1, scale: 1 }}
              transition={{ x: glide, y: glide, opacity: { duration: 0.4, delay: entered ? 0 : 1.95 }, scale: { duration: 0.5, ease: BACK, delay: entered ? 0 : 1.95 } }}
              aria-hidden="true"
            >
              <motion.div
                className="cb-tip absolute left-1/2 top-0 min-w-[164px] rounded-xl px-3 py-2.5 text-xs"
                initial={false}
                animate={{ x: `-${10 + (shown / 11) * 80}%` }}
                transition={glide}
              >
                <p className="mb-[7px] flex items-center justify-between gap-2 font-semibold">
                  <span>{MONTHS[shown]} {yr}</span>
                  {isFc(shown) && <em className="rounded-[5px] bg-[rgba(142,195,234,.25)] px-1.5 py-px text-[11px] not-italic">Forecast</em>}
                </p>
                <dl className="m-0 grid gap-1">
                  <div className="flex justify-between gap-[18px]"><dt className="opacity-70">Revenue</dt><dd className="m-0 font-semibold"><Count value={v * 1000} format={money} duration={0.6} /></dd></div>
                  <div className="flex justify-between gap-[18px]"><dt className="opacity-70">Orders</dt><dd className="m-0 font-semibold"><Count value={(v * 1000) / AOV[scope]} format={num} duration={0.6} /></dd></div>
                  <div className="flex justify-between gap-[18px]">
                    <dt className="opacity-70">vs last year</dt>
                    <dd className={`m-0 font-semibold ${yoy === null ? "" : yoy >= 0 ? "is-up" : "is-down"}`}>{yoy === null ? "—" : `${yoy >= 0 ? "+" : "−"}${Math.abs(yoy * 100).toFixed(1)}%`}</dd>
                  </div>
                </dl>
              </motion.div>
            </motion.div>
          </div>
        </div>
        <p className="sr-only" aria-live="polite">{MONTHS[shown]} {yr}: {money(v * 1000)} revenue{isFc(shown) ? " (forecast)" : ""}.</p>
      </div>
    </>
  );
}

function Heatmap({ scope }: { scope: Scope }) {
  const h = heat(scope);
  const max = Math.max(...h.flat());
  const level = (v: number) => (v <= 0 ? 0 : Math.max(1, Math.ceil((v / max) * 4)));
  const [hot, setHot] = useState<{ r: number; c: number; x: number; y: number } | null>(null);
  const cardRef = useRef<HTMLDivElement>(null);
  const first = useRef(true);
  useEffect(() => { first.current = false; }, []);
  const busiest = h.flatMap((row, r) => row.map((v, c) => ({ v, r, c }))).sort((a, b) => b.v - a.v)[0];
  const show = (r: number, c: number, el: HTMLElement) => {
    const card = cardRef.current?.getBoundingClientRect();
    const rc = el.getBoundingClientRect();
    if (!card) return;
    setHot({ r, c, x: rc.left - card.left + rc.width / 2, y: rc.top - card.top });
  };
  return (
    <div ref={cardRef} className="relative">
      <header className="mb-3.5 flex min-h-8 items-center gap-2.5">
        <h2 className="flex items-center gap-1.5 text-[15px] font-semibold">Visits by time <InfoDot text="When people visit the website and walk into the shops, last 4 weeks." /></h2>
        <div className="cb-faint ml-auto flex items-center gap-1 text-[11px]" aria-hidden="true">
          <span className="mx-[3px]">0</span>
          {[0, 1, 2, 3, 4].map((l) => <i key={l} className={`h-3.5 w-3.5 rounded ${l >= 3 ? "max-sm:hidden" : ""}`} style={{ background: `var(--cb-heat-${l})` }} />)}
          <span className="mx-[3px]">{max >= 1000 ? `${Math.round(max / 1000)}k+` : max}</span>
        </div>
      </header>
      <div className="grid grid-cols-[98px_repeat(7,minmax(0,1fr))] items-center gap-[7px] max-md:grid-cols-[50px_repeat(7,minmax(0,1fr))] max-md:gap-[5px]" role="img" aria-label={busiest ? `Busiest: ${DAYS[busiest.c]} ${DAYPARTS[busiest.r]} with ${num(busiest.v)} visits.` : "Visits by time"} onPointerLeave={() => setHot(null)}>
        <span />
        {DAYS.map((d) => <span key={d} className="cb-faint text-center text-[11px]">{d}</span>)}
        {h.map((row, r) => (
          <div key={r} className="contents">
            <span className="cb-faint whitespace-nowrap text-[11px]"><span className="max-md:hidden">{DAYPARTS[r]}</span><span className="md:hidden">{DAYPART_SHORT[r]}</span></span>
            {row.map((v, c) => {
              const dist = Math.hypot(r - 1.5, c - 3);
              return (
                <span key={c} className="h-8 max-md:h-[26px]" onPointerEnter={(e) => show(r, c, e.currentTarget)}>
                  <motion.i
                    key={`${scope}`}
                    className="block h-full rounded-[10px] max-md:rounded-[7px]"
                    style={{ background: `var(--cb-heat-${level(v)})`, boxShadow: hot && hot.r === r && hot.c === c ? "0 0 0 2px var(--cb-surface), 0 0 0 3.5px var(--cb-primary)" : undefined, transition: "background-color .35s, box-shadow .2s" }}
                    initial={first.current ? { scale: 0.3, opacity: 0 } : { scale: 0.55, opacity: 0.4 }}
                    animate={{ scale: 1, opacity: 1 }}
                    transition={first.current ? { duration: 0.7, ease: BACK, delay: 0.6 + (r * 7 + c) * 0.027 } : { duration: 0.6, ease: BACK, delay: 0.1 + dist * 0.06 }}
                  />
                </span>
              );
            })}
          </div>
        ))}
      </div>
      <AnimatePresence>
        {hot && (
          <motion.div
            className="cb-tip pointer-events-none absolute left-0 top-0 z-[3] grid gap-px whitespace-nowrap rounded-[10px] px-[11px] py-[7px] text-xs"
            initial={{ opacity: 0, scale: 0.94, x: hot.x, y: hot.y - 52 }}
            animate={{ opacity: 1, scale: 1, x: hot.x, y: hot.y - 52 }}
            exit={{ opacity: 0, scale: 0.94 }}
            transition={{ x: { duration: 0.35, ease: [0.22, 1, 0.36, 1] }, y: { duration: 0.35, ease: [0.22, 1, 0.36, 1] }, default: { duration: 0.25, ease: BACK } }}
            style={{ translateX: "-50%" }}
            aria-hidden="true"
          >
            <b className="font-semibold">{num(h[hot.r]?.[hot.c] ?? 0)} visits</b>
            <span className="opacity-70">{DAYS[hot.c]}, {DAYPARTS[hot.r]}</span>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

const GAP = 1.4;
function Donut({ scope }: { scope: Scope }) {
  const v = visitSplit(scope);
  const [focus, setFocus] = useState(-1);
  const first = useRef(true);
  useEffect(() => { first.current = false; }, []);
  let acc = 0;
  const segs = v.parts.map((p) => { const s = { start: acc, len: (p.value / v.total) * 100 }; acc += s.len; return s; });
  const big = v.parts.reduce((b, p, j) => (p.value > (v.parts[b]?.value ?? 0) ? j : b), 0);
  const k = focus < 0 ? big : focus;
  const p = v.parts[k];
  return (
    <>
      <header className="mb-3.5 flex min-h-8 items-center"><h2 className="flex items-center gap-1.5 text-[15px] font-semibold">{v.label} <InfoDot text="Visits this month and where they came from." /></h2></header>
      <div className="grid grid-cols-[minmax(0,1fr)_168px] items-center gap-[18px] max-sm:grid-cols-1">
        <div className="min-w-0">
          <p className="text-[26px] font-semibold leading-[1.1] tracking-[-0.025em]"><Count value={v.total} format={num} duration={1.3} delay={first.current ? 0.8 : 0.1} /></p>
          <p className="cb-faint mt-1.5 flex items-center gap-1.5 text-[12.5px]">vs last month <Delta v={v.delta} /></p>
          <ul className="m-0 mt-3.5 grid list-none gap-0.5 p-0">
            {v.parts.map((part, i) => (
              <li key={i}>
                <button
                  type="button"
                  aria-pressed={focus === i}
                  aria-label={`${part.label}: ${num(part.value)} (${Math.round((part.value / v.total) * 100)}%)`}
                  onPointerEnter={() => setFocus(i)}
                  onPointerLeave={() => setFocus(-1)}
                  onFocus={() => setFocus(i)}
                  onBlur={() => setFocus(-1)}
                  onClick={() => setFocus((f) => (f === i ? -1 : i))}
                  className={`-ml-2 flex w-full items-center gap-[9px] rounded-[9px] px-2 py-1.5 transition-[background-color,opacity] duration-200 hover:bg-[var(--cb-well)] ${focus >= 0 && focus !== i ? "opacity-40" : ""}`}
                >
                  <i className="h-2.5 w-2.5 flex-none rounded-[3px]" style={{ background: `var(--cb-c${i + 1})` }} />
                  <motion.span key={`${scope}-${part.label}`} className="cb-muted flex-1 text-left text-[12.5px]" initial={first.current ? false : { opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.45, delay: 0.1 + i * 0.05 }}>{part.label}</motion.span>
                  <b className="text-[12.5px] font-semibold"><Count value={part.value} format={num} duration={1.1} delay={first.current ? 0.8 : 0.1} /></b>
                </button>
              </li>
            ))}
          </ul>
        </div>
        <div className="relative aspect-square w-[168px] max-sm:row-start-1 max-sm:w-40 max-sm:justify-self-center">
          <svg viewBox="0 0 160 160" className="block h-full w-full overflow-visible" role="img" aria-label={`${v.label} by source`}>
            <circle cx="80" cy="80" r="62" fill="none" stroke="var(--cb-well)" strokeWidth={20} />
            {segs.map((s, i) => (
              <motion.circle
                key={i}
                cx="80" cy="80" r="62" fill="none" strokeWidth={20}
                stroke={`var(--cb-c${i + 1})`}
                className="cursor-pointer"
                onPointerEnter={() => setFocus(i)}
                onPointerLeave={() => setFocus(-1)}
                initial={{ pathLength: 0, rotate: -90 }}
                animate={{ pathLength: Math.max(0, s.len - GAP) / 100, rotate: -90 + (s.start + GAP / 2) * 3.6, opacity: focus < 0 || focus === i ? 1 : 0.32, scale: focus === i ? 1.06 : 1 }}
                transition={{ pathLength: { duration: first.current ? 1.1 : 0.9, ease: IN_OUT, delay: first.current ? 0.7 + i * 0.18 : 0.1 }, rotate: { duration: first.current ? 1.1 : 0.9, ease: IN_OUT, delay: first.current ? 0.7 + i * 0.18 : 0.1 }, default: { duration: 0.45, ease: [0.22, 1, 0.36, 1] } }}
                style={{ originX: "50%", originY: "50%" }}
              />
            ))}
          </svg>
          <div className="pointer-events-none absolute inset-0 grid place-content-center text-center">
            <b className="text-[26px] font-semibold leading-[1.1] tracking-[-0.03em]"><Count value={p ? (p.value / v.total) * 100 : 0} format={(n) => `${Math.round(n)}%`} duration={0.6} /></b>
            <small className="cb-faint text-xs">{p?.label}</small>
          </div>
        </div>
      </div>
    </>
  );
}

function DashboardView({ storeName, onGo, toast }: { storeName: string; onGo: (v: View) => void; toast: (t: string) => void }) {
  const [scope, setScope] = useState<Scope>("all");
  const [exported, setExported] = useState(false);
  const k = KPI[scope];
  const r = revenue(scope, "cur");
  const rev = (r[MONTH] ?? 0) * 1000, prevRev = (r[MONTH - 1] ?? 1) * 1000;
  const last3 = [r[MONTH - 2] ?? 0, r[MONTH - 1] ?? 0, r[MONTH] ?? 0];
  const doExport = () => {
    const label = { all: "overview", online: "online", store: "in-store" }[scope];
    const rows: (string | number)[][] = [
      [storeName, `Dashboard export (${label})`], [],
      ["Key figure", "Value"], ["Active sales", k.active], ["Revenue", rev], ["Units sold", k.units], ["Conversion rate", pct(k.conv, 1)], ["Sales score", k.score], [],
      ["Month", `Revenue ${YEAR} (USD)`], ...MONTHS.map((m, i) => [m + (i > MONTH ? " (forecast)" : ""), Math.round((r[i] ?? 0) * 1000)]),
    ];
    const csv = rows.map((row) => row.map((c) => (/[",\n]/.test(String(c)) ? `"${String(c).replace(/"/g, '""')}"` : String(c))).join(",")).join("\n");
    try {
      const url = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
      const a = document.createElement("a");
      a.href = url; a.download = `corbel-${label}-${YEAR}.csv`; a.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch { /* a sandboxed preview may block downloads: the toast still confirms */ }
    setExported(true);
    window.setTimeout(() => setExported(false), 1600);
    toast(`Exported corbel-${label}-${YEAR}.csv`);
  };
  return (
    <div className="flex flex-col gap-4">
      <motion.div className="flex flex-wrap items-center justify-between gap-2.5" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.6, delay: 0.15 }}>
        <div className="max-sm:flex-1 max-sm:[&>div]:w-full">
          <Segmented tabs label="Sales channel" items={SCOPES} value={scope} onChange={setScope} />
        </div>
        <p className="cb-faint flex items-center gap-1.5 text-[12.5px] max-md:hidden"><Clock size={15} aria-hidden="true" />October {YEAR}, month to date</p>
        <div className="flex gap-2 max-sm:w-full">
          <button type="button" className="cb-btn max-sm:flex-1" onClick={() => onGo("orders")}><ShoppingCart size={16} aria-hidden="true" />Open orders</button>
          <button type="button" className="cb-btn cb-btn-ink max-sm:flex-1" onClick={doExport}>
            <motion.span key={String(exported)} initial={{ scale: 0.72 }} animate={{ scale: 1 }} transition={{ duration: 0.55, ease: BACK }} className="inline-flex">
              {exported ? <Check size={16} aria-hidden="true" /> : <Download size={16} aria-hidden="true" />}
            </motion.span>
            Export
          </button>
        </div>
      </motion.div>

      <div className="@container" role="tabpanel" aria-label={SCOPES.find((s) => s.id === scope)?.label}>
        <div className="grid grid-cols-12 gap-4 max-sm:gap-3">
          <section aria-label="Key figures" className="col-span-12 grid grid-cols-2 gap-4 max-sm:gap-2.5 @[760px]:grid-cols-4">
            <KpiTile i={0} tone="sky" label="Active sales" tip="Value of orders placed but not yet delivered." value={k.active} format={money} delta={k.activeD} more="See orders" onMore={() => onGo("orders")}>
              <MiniBars values={last3} delay={0.45} />
            </KpiTile>
            <KpiTile i={1} tone="mint" label="Revenue" tip="Revenue this month across the channels shown." value={rev} format={money} delta={(rev - prevRev) / prevRev} more="See orders" onMore={() => onGo("orders")}>
              <Spark scope={scope} delay={0.45} />
            </KpiTile>
            <KpiTile i={2} tone="lemon" label="Units sold" tip="Items sold this month against the monthly target." value={k.units} format={num} delta={k.unitsD} more="See workspace" onMore={() => onGo("workspace")}>
              <MiniRing share={Math.min(1, k.units / UNIT_TARGET[scope])} delay={0.45} />
            </KpiTile>
            <KpiTile i={3} tone="coral" label="Conversion rate" tip="Share of visits that end in an order." value={k.conv} format={(n) => pct(n, 1)} delta={k.convD} points more="See orders" onMore={() => onGo("orders")}>
              <Equaliser values={EQ[scope]} delay={0.45} />
            </KpiTile>
          </section>

          <Land i={1} className="cb-ocean col-span-12 flex flex-col p-5 max-sm:p-4 @[700px]:grid @[700px]:grid-cols-2 @[700px]:items-center @[700px]:gap-x-6 @[1100px]:col-span-4 @[1100px]:flex" label="Sales performance">
            <header className="mb-3.5 flex min-h-8 items-center @[700px]:col-span-2"><h2 className="flex items-center gap-1.5 text-[15px] font-semibold">Sales performance <InfoDot text="A score out of 100 from revenue, orders and conversion against plan." /></h2></header>
            <Gauge score={k.score} scoreD={k.scoreD} />
            <div className="flex flex-col @[1100px]:contents">
              <AnimatePresence mode="wait" initial={false}>
                <motion.div key={k.note[0]} className="mt-4 grid gap-1" aria-live="polite" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -6, transition: { duration: 0.2 } }} transition={{ duration: 0.5, ease: [0.22, 1, 0.36, 1] }}>
                  <h3 className="text-sm font-semibold">{k.note[0]}</h3>
                  <p className="cb-muted text-[12.5px]">{k.note[1]}</p>
                </motion.div>
              </AnimatePresence>
              <button type="button" onClick={() => onGo("workspace")} className="mt-auto inline-flex items-center gap-1.5 self-start pt-3.5 text-[12.5px] font-semibold underline decoration-[var(--cb-line-2)] underline-offset-[3px] hover:decoration-current">
                Improve your score <ArrowRight size={14} aria-hidden="true" />
              </button>
            </div>
          </Land>

          <Land i={2} className="cb-pane col-span-12 p-5 max-sm:p-4 @[1100px]:col-span-8" label="Revenue">
            <RevenueChart scope={scope} />
          </Land>

          <Land i={3} className="cb-pane col-span-12 p-5 max-sm:p-4 @[1100px]:col-span-7" label="Visits by time">
            <Heatmap scope={scope} />
          </Land>

          <Land i={4} className="cb-pane col-span-12 p-5 max-sm:p-4 @[1100px]:col-span-5" label="Visits">
            <Donut scope={scope} />
          </Land>
        </div>
      </div>
    </div>
  );
}

/* =========================================================================
   Orders
   ========================================================================= */
type OrderTab = "all" | OrderStatus;
const ORDER_TABS: { id: OrderTab; label: string }[] = [
  { id: "all", label: "All" }, { id: "pending", label: "Pending" }, { id: "paid", label: "Paid" },
  { id: "packed", label: "Packed" }, { id: "shipped", label: "Shipped" }, { id: "delivered", label: "Delivered" },
];

function StatusDot({ s }: { s: OrderStatus }) {
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap text-[12.5px] font-medium">
      <span className="h-2 w-2 rounded-full" style={{ background: STATUS_DOT[s] }} aria-hidden="true" />
      {STATUS_LABEL[s]}
    </span>
  );
}

function OrdersView({ orders, onOpen }: { orders: Order[]; onOpen: (id: string) => void }) {
  const [tab, setTab] = useState<OrderTab>("all");
  const [ch, setCh] = useState<"all" | Channel>("all");
  const [q, setQ] = useState("");
  const counts = useMemo(() => {
    const c: Partial<Record<OrderTab, number>> = { all: orders.length };
    FLOW.forEach((s) => { c[s] = orders.filter((o) => o.status === s).length; });
    return c;
  }, [orders]);
  const shown = orders.filter((o) =>
    (tab === "all" || o.status === tab) && (ch === "all" || o.channel === ch) &&
    (!q.trim() || `${o.id} ${o.customer} ${o.city}`.toLowerCase().includes(q.trim().toLowerCase().replace(/^#/, ""))));
  const open = orders.filter(isOpen);
  const week = orders.filter((o) => o.placed < 7 * 1440);
  const weekRev = week.reduce((s, o) => s + orderTotal(o), 0);
  const stats = [
    { label: "Open orders", value: open.length, f: num, meta: `${money(open.reduce((s, o) => s + orderTotal(o), 0))} waiting to ship` },
    { label: "Ready to ship", value: orders.filter((o) => o.status === "packed").length, f: num, meta: "Packed and labelled" },
    { label: "Sales, last 7 days", value: weekRev, f: money, meta: `${week.length} orders` },
    { label: "Average order", value: weekRev / Math.max(1, week.length), f: money2, meta: "Online and in store" },
  ];
  return (
    <div className="flex flex-col gap-4">
      <section aria-label="Order figures" className="grid grid-cols-2 gap-4 max-sm:gap-2.5 xl:grid-cols-4">
        {stats.map((s, i) => (
          <motion.div
            key={s.label}
            className={`${i === 0 ? "cb-tile cb-sky" : "cb-pane"} grid min-w-0 content-start gap-1.5 rounded-[22px] px-5 py-[18px] max-sm:p-4`}
            initial={{ opacity: 0, y: 26, scale: 0.985 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            transition={{ duration: 0.9, ease: EXPO, delay: 0.1 + i * 0.07 }}
          >
            <p className="cb-muted text-[12.5px] font-semibold">{s.label}</p>
            <p className="text-[26px] font-semibold leading-[1.1] tracking-[-0.025em] max-sm:text-[22px]"><Count value={s.value} format={s.f} duration={1.1} delay={0.3} /></p>
            <p className="cb-faint truncate text-[12.5px]">{s.meta}</p>
          </motion.div>
        ))}
      </section>

      <motion.div className="grid gap-3" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.6, delay: 0.3 }}>
        <div className="cb-noscroll -m-[3px] overflow-x-auto p-[3px]">
          <div className="min-w-max">
            <Segmented tabs label="Order status" items={ORDER_TABS} value={tab} onChange={setTab} counts={counts} />
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          <div className="flex flex-wrap gap-1.5" role="group" aria-label="Channel">
            {([["all", "All channels"], ["online", "Online"], ["store", "In store"]] as const).map(([id, label]) => (
              <button
                key={id}
                type="button"
                aria-pressed={ch === id}
                onClick={() => setCh(id)}
                className={`h-8 rounded-full px-[13px] text-[12.5px] font-semibold transition-colors ${ch === id ? "bg-[var(--cb-pill)] text-[var(--cb-on-pill)]" : "cb-muted bg-[var(--cb-glass-2)] shadow-[inset_0_0_0_1px_var(--cb-line)] hover:text-[var(--cb-text)]"}`}
              >
                {label}
              </button>
            ))}
          </div>
          <label className="relative ml-auto min-w-0 flex-[1_1_220px] sm:max-w-[320px]">
            <span className="sr-only">Search orders</span>
            <Search size={16} className="cb-faint pointer-events-none absolute left-[13px] top-1/2 -translate-y-1/2" aria-hidden="true" />
            <input className="cb-input rounded-full pl-9 max-md:text-base" placeholder="Order, customer or city" value={q} onChange={(e) => setQ(e.target.value)} />
          </label>
        </div>
      </motion.div>

      <Land i={4} className="cb-pane overflow-hidden" label="Orders">
        <div className="cb-scroll overflow-x-auto">
          <table className="w-full border-collapse text-[13.5px]">
            <thead>
              <tr className="cb-muted bg-[var(--cb-surface-2)] text-left text-xs">
                <th scope="col" className="whitespace-nowrap border-b border-[var(--cb-line)] py-2.5 pl-5 pr-3.5 font-semibold max-sm:pl-4">Order</th>
                <th scope="col" className="whitespace-nowrap border-b border-[var(--cb-line)] px-3.5 py-2.5 font-semibold">Customer</th>
                <th scope="col" className="whitespace-nowrap border-b border-[var(--cb-line)] px-3.5 py-2.5 font-semibold max-md:hidden">Placed</th>
                <th scope="col" className="whitespace-nowrap border-b border-[var(--cb-line)] px-3.5 py-2.5 font-semibold max-lg:hidden">Channel</th>
                <th scope="col" className="whitespace-nowrap border-b border-[var(--cb-line)] px-3.5 py-2.5 text-right font-semibold max-md:hidden">Items</th>
                <th scope="col" className="whitespace-nowrap border-b border-[var(--cb-line)] px-3.5 py-2.5 text-right font-semibold">Total</th>
                <th scope="col" className="whitespace-nowrap border-b border-[var(--cb-line)] py-2.5 pl-3.5 pr-5 font-semibold max-sm:hidden">Status</th>
              </tr>
            </thead>
            <tbody key={`${tab}-${ch}`}>
              {shown.map((o, i) => (
                <motion.tr
                  key={o.id}
                  tabIndex={0}
                  aria-label={`Order ${o.id}, ${o.customer}, ${STATUS_LABEL[o.status]}`}
                  onClick={() => onOpen(o.id)}
                  onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onOpen(o.id); } }}
                  className="cb-row cursor-pointer border-b border-[var(--cb-line)] last:border-b-0 focus-visible:outline-offset-[-2px]"
                  initial={{ opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.5, ease: [0.22, 1, 0.36, 1], delay: Math.min(i, 10) * 0.035 + 0.1 }}
                >
                  <td className="h-[52px] whitespace-nowrap py-1.5 pl-5 pr-3.5 font-semibold tracking-[.01em] max-sm:pl-4">{o.id}</td>
                  <td className="whitespace-nowrap px-3.5 py-1.5">
                    <span className="flex items-center gap-2.5 leading-[1.3]">
                      <Avatar m={{ initials: initialsOf(o.customer), name: o.customer, hue: o.hue }} size={28} />
                      <span className="min-w-0"><b className="block font-semibold">{o.customer}</b><small className="cb-faint block text-xs">{o.city}</small></span>
                    </span>
                  </td>
                  <td className="cb-muted whitespace-nowrap px-3.5 py-1.5 max-md:hidden">{relTime(o.placed)}</td>
                  <td className="whitespace-nowrap px-3.5 py-1.5 max-lg:hidden">
                    <span className="cb-muted inline-flex items-center gap-1.5">{o.channel === "online" ? <Globe size={15} aria-hidden="true" /> : <Store size={15} aria-hidden="true" />}{o.channel === "online" ? "Online" : "In store"}</span>
                  </td>
                  <td className="whitespace-nowrap px-3.5 py-1.5 text-right max-md:hidden">{itemsOf(o)}</td>
                  <td className="whitespace-nowrap px-3.5 py-1.5 text-right font-semibold">{money2(orderTotal(o))}<span className="block text-left sm:hidden"><StatusDot s={o.status} /></span></td>
                  <td className="whitespace-nowrap py-1.5 pl-3.5 pr-5 max-sm:hidden"><StatusDot s={o.status} /></td>
                </motion.tr>
              ))}
            </tbody>
          </table>
          {!shown.length && (
            <div className="cb-muted grid place-items-center gap-1.5 px-4 py-14 text-center">
              <b className="font-semibold text-[var(--cb-text)]">No orders here</b>
              <span>Try another status or clear the search.</span>
            </div>
          )}
        </div>
      </Land>
    </div>
  );
}

/** A side sheet that floats inside the window, like a drawer card. */
function Sheet({ open, onClose, title, children, footer }: { open: boolean; onClose: () => void; title: ReactNode; children: ReactNode; footer?: ReactNode }) {
  const closeRef = useRef<HTMLButtonElement>(null);
  const back = useRef<HTMLElement | null>(null);
  useEffect(() => {
    if (!open) return;
    back.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const t = window.setTimeout(() => closeRef.current?.focus(), 60);
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    return () => { window.clearTimeout(t); window.removeEventListener("keydown", onKey); back.current?.focus(); };
  }, [open, onClose]);
  return (
    <AnimatePresence>
      {open && (
        <div className="fixed inset-0 z-[70]">
          <motion.div className="absolute inset-0 bg-[rgba(14,24,32,.28)] backdrop-blur-[6px] [.cb[data-theme=dark]_&]:bg-black/60" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.25 }} onClick={onClose} />
          <motion.div
            role="dialog"
            aria-modal="true"
            aria-label={typeof title === "string" ? title : "Details"}
            className="cb-float absolute bottom-3 right-3 top-3 flex w-[min(460px,calc(100vw-24px))] flex-col overflow-hidden rounded-[28px] max-sm:inset-0 max-sm:w-full max-sm:rounded-none"
            initial={{ x: "105%" }}
            animate={{ x: 0 }}
            exit={{ x: "105%" }}
            transition={{ duration: 0.55, ease: EXPO }}
          >
            <div className="flex items-center gap-2.5 border-b border-[var(--cb-line)] px-[22px] py-5">
              <h2 className="text-[22px] font-bold tracking-[-0.02em]">{title}</h2>
              <button ref={closeRef} type="button" onClick={onClose} aria-label="Close" className="cb-muted ml-auto grid h-9 w-9 place-items-center rounded-full transition-colors hover:bg-[var(--cb-well)] hover:text-[var(--cb-text)]"><X size={18} aria-hidden="true" /></button>
            </div>
            <div className="cb-scroll grid flex-1 content-start gap-[18px] overflow-y-auto p-[22px]">{children}</div>
            {footer && <div className="flex items-center justify-end gap-2 border-t border-[var(--cb-line)] px-[22px] py-3.5 max-sm:pb-[max(14px,env(safe-area-inset-bottom))]">{footer}</div>}
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
}

function OrderSheet({ order, onClose, onAdvance }: { order: Order | null; onClose: () => void; onAdvance: (id: string) => void }) {
  const [held, setHeld] = useState<Order | null>(order);
  useEffect(() => { if (order) setHeld(order); }, [order]);
  const o = order ?? held;
  const reach = o ? FLOW.indexOf(o.status) : 0;
  const next = o ? FLOW[reach + 1] : undefined;
  return (
    <Sheet
      open={!!order}
      onClose={onClose}
      title={o ? `Order ${o.id}` : "Order"}
      footer={o && (next ? (
        <button type="button" className="cb-btn cb-btn-ink" onClick={() => onAdvance(o.id)}>Mark as {STATUS_LABEL[next].toLowerCase()}</button>
      ) : (
        <button type="button" className="cb-btn cb-btn-ink" onClick={onClose}>Done</button>
      ))}
    >
      {o && (
        <>
          <div className="cb-faint flex flex-wrap items-center gap-x-3 gap-y-1 text-[12.5px]">
            <StatusDot s={o.status} /><span>Placed {relTime(o.placed)}</span>
            <span className="inline-flex items-center gap-1.5">{o.channel === "online" ? <Globe size={14} aria-hidden="true" /> : <Store size={14} aria-hidden="true" />}{o.channel === "online" ? "Online" : "In store"}</span>
          </div>
          {/* the stepper: its line grows to the current step */}
          <ol className="relative m-0 grid list-none grid-cols-5 p-0" aria-label={`Fulfilment: ${STATUS_LABEL[o.status]}`}>
            <span className="cb-well absolute left-[10%] right-[10%] top-[13px] h-[3px] rounded-full" aria-hidden="true">
              <motion.span className="block h-full origin-left rounded-full bg-[var(--cb-primary)]" initial={{ scaleX: 0 }} animate={{ scaleX: reach / 4 }} transition={{ duration: 0.8, ease: EXPO, delay: 0.25 }} />
            </span>
            {FLOW.map((s, i) => {
              const done = i <= reach;
              return (
                <li key={s} className="relative grid justify-items-center gap-1.5 text-center" aria-current={i === reach ? "step" : undefined}>
                  <motion.span
                    className={`grid h-7 w-7 place-items-center rounded-full text-[11px] font-bold ${done ? "bg-[var(--cb-pill)] text-[var(--cb-on-pill)]" : "bg-[var(--cb-surface)] shadow-[inset_0_0_0_1.5px_var(--cb-line-2)] cb-faint"}`}
                    initial={false}
                    animate={{ scale: i === reach ? [0.7, 1.12, 1] : 1 }}
                    transition={{ duration: 0.6, ease: BACK, delay: 0.25 + i * 0.08 }}
                  >
                    {done ? <Check size={14} strokeWidth={2.6} aria-hidden="true" /> : i + 1}
                  </motion.span>
                  <span className={`text-[11px] ${i === reach ? "font-semibold" : "cb-faint"}`}>{STATUS_LABEL[s]}</span>
                </li>
              );
            })}
          </ol>
          <section className="grid gap-3 border-t border-[var(--cb-line)] pt-[18px]" aria-label="Items">
            <h3 className="text-[15px] font-semibold">Items</h3>
            <ul className="m-0 grid list-none gap-3 p-0">
              {o.lines.map((l) => (
                <li key={l.name} className="flex items-center gap-3">
                  <span className="cb-thumb h-10 w-10 rounded-xl text-[13px]" style={{ ["--h" as string]: String(l.hue) } as CSSProperties} aria-hidden="true">{initialsOf(l.name)}</span>
                  <span className="min-w-0 flex-1"><b className="block truncate font-semibold">{l.name}</b><small className="cb-faint text-xs">{l.qty} × {money2(l.price)}</small></span>
                  <b className="font-semibold">{money2(l.qty * l.price)}</b>
                </li>
              ))}
            </ul>
            <dl className="m-0 grid gap-1.5 text-[13.5px]">
              <div className="cb-muted flex justify-between"><dt>Subtotal</dt><dd className="m-0">{money2(subtotal(o))}</dd></div>
              <div className="cb-muted flex justify-between"><dt>Shipping</dt><dd className="m-0">{shippingOf(o) ? money2(shippingOf(o)) : "Free"}</dd></div>
              <div className="flex justify-between border-t border-dashed border-[var(--cb-line-2)] pt-2 text-[15px] font-semibold"><dt>Total</dt><dd className="m-0">{money2(orderTotal(o))}</dd></div>
            </dl>
          </section>
          <section className="grid grid-cols-2 gap-3" aria-label="Delivery and payment">
            <div className="cb-well rounded-[14px] p-3.5"><h3 className="cb-faint mb-1 text-xs font-semibold">{o.channel === "store" ? "Pickup" : "Ship to"}</h3><p className="text-[13px]">{o.customer}<br />{o.address}</p></div>
            <div className="cb-well rounded-[14px] p-3.5"><h3 className="cb-faint mb-1 text-xs font-semibold">Payment</h3><p className="text-[13px]">{o.payment}<br /><span className="cb-muted">{o.status === "pending" ? "Authorised, not captured" : "Captured"}</span></p></div>
          </section>
          <section className="grid gap-3 border-t border-[var(--cb-line)] pt-[18px]" aria-label="Activity">
            <h3 className="text-[15px] font-semibold">Activity</h3>
            <ol className="m-0 grid list-none gap-3 p-0">
              <AnimatePresence initial={false}>
                {[...o.history].reverse().map((h) => (
                  <motion.li key={h.status} layout className="flex gap-3" initial={{ opacity: 0, x: -10 }} animate={{ opacity: 1, x: 0 }} transition={{ duration: 0.45, ease: [0.22, 1, 0.36, 1] }}>
                    <span className="mt-1.5 h-2 w-2 flex-none rounded-full" style={{ background: STATUS_DOT[h.status] }} aria-hidden="true" />
                    <span className="grid"><b className="text-[13.5px] font-semibold">{h.status === "pending" ? "Order placed" : `Marked as ${STATUS_LABEL[h.status].toLowerCase()}`}</b><small className="cb-faint text-xs">{relTime(h.ago)} · {h.by}</small></span>
                  </motion.li>
                ))}
              </AnimatePresence>
            </ol>
          </section>
        </>
      )}
    </Sheet>
  );
}

/* =========================================================================
   Settings: the template's own page. Profile with Appearance (theme and the
   four palettes, applied at once), Store, Notifications and Team. Profile,
   Store and Notifications edit a draft; a save bar rises with Save and
   Discard. Appearance and Team act straight away.
   ========================================================================= */
type SetTab = "profile" | "store" | "notifications" | "team";
const SET_TABS: { id: SetTab; label: string }[] = [
  { id: "profile", label: "Profile" },
  { id: "store", label: "Store" },
  { id: "notifications", label: "Notifications" },
  { id: "team", label: "Team" },
];
type NotifyKey = "orders" | "stock" | "messages" | "weekly" | "marketing";
const NOTIFY: { id: NotifyKey; label: string; desc: string }[] = [
  { id: "orders", label: "New orders", desc: "A ping for every order, online or in the shops." },
  { id: "stock", label: "Low stock", desc: "When a product falls below its reorder point." },
  { id: "messages", label: "Customer messages", desc: "New chats, emails and Instagram messages." },
  { id: "weekly", label: "Weekly report", desc: "Sales, top products and visits, every Monday at 8 AM." },
  { id: "marketing", label: "Product news", desc: "New Corbel features and tips, about once a month." },
];
const ZONES: [string, string][] = [
  ["America/Los_Angeles", "Pacific time, Los Angeles"], ["America/Denver", "Mountain time, Denver"],
  ["America/Chicago", "Central time, Chicago"], ["America/New_York", "Eastern time, New York"],
  ["Europe/London", "United Kingdom, London"], ["Europe/Berlin", "Central Europe, Berlin"],
];
const ROLES = ["Admin", "Store manager", "Marketing", "Fulfilment", "Support", "Viewer"];
/** The palettes on offer; each swatch shows its four tile colours. */
const PALETTE_OPTS: { id: CorbelPalette; label: string; sw: string[] }[] = [
  { id: "mono", label: "Mono", sw: ["#121212", "#ffffff", "#e2e2de", "#a6a6a1"] },
  { id: "pastel", label: "Pastel", sw: ["#a9d2f1", "#a7e1ca", "#f1e08f", "#f6b4a3"] },
  { id: "ocean", label: "Ocean", sw: ["#173f5f", "#9fcbef", "#9fdce0", "#8fc6d6"] },
  { id: "sage", label: "Sage", sw: ["#234a3a", "#bfe0c4", "#ece2a8", "#e9c9a7"] },
];
const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;
const CALM: [number, number, number, number] = [0.22, 1, 0.36, 1];

interface Shop { street: string; city: string; hours: string }
interface SetDraft {
  name: string; email: string; store: string; currency: string; timezone: string;
  notify: Record<NotifyKey, boolean>;
  shops: { main: Shop; harbor: Shop };
}
interface Mate { name: string; email: string; role: string; hue: number; pending?: boolean }

function Switch({ on, onChange, label }: { on: boolean; onChange: (v: boolean) => void; label: string }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={on}
      aria-label={label}
      onClick={() => onChange(!on)}
      className={`relative inline-flex h-7 w-12 flex-none items-center rounded-full p-[3px] transition-colors duration-300 ${on ? "bg-[var(--cb-pill)]" : "bg-[var(--cb-line-2)]"}`}
    >
      <motion.span
        aria-hidden="true"
        className={`block h-[22px] w-[22px] rounded-full shadow-[0_1px_3px_rgba(0,0,0,.2)] ${on ? "bg-[var(--cb-on-pill)]" : "bg-white"}`}
        initial={false}
        animate={{ x: on ? 20 : 0 }}
        transition={{ duration: 0.4, ease: CALM }}
      />
    </button>
  );
}

function Field({ label, children, hint, err, wide = false }: { label: string; children: ReactNode; hint?: string; err?: string | null; wide?: boolean }) {
  return (
    <label className={`grid min-w-0 gap-1.5 ${wide ? "sm:col-span-2" : ""}`}>
      <span className="cb-muted text-[12.5px] font-semibold">{label}</span>
      {children}
      {err ? <span className="text-[12px] font-semibold text-[var(--cb-down)]">{err}</span> : hint ? <span className="cb-faint text-[12px]">{hint}</span> : null}
    </label>
  );
}

function SetCard({ i, title, sub, children, action }: { i: number; title: string; sub: string; children: ReactNode; action?: ReactNode }) {
  return (
    <motion.section
      aria-label={title}
      className="cb-pane grid gap-[18px] p-4 sm:px-[22px] sm:py-5"
      initial={{ opacity: 0, y: 16 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.7, ease: CALM, delay: 0.05 + i * 0.07 }}
    >
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 className="text-[17px] font-semibold tracking-[-0.01em]">{title}</h2>
          <p className="cb-faint mt-0.5 text-[13px]">{sub}</p>
        </div>
        {action}
      </header>
      {children}
    </motion.section>
  );
}

function Row({ title, desc, children, id }: { title: string; desc: string; children: ReactNode; id?: string }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-3">
      <span className="grid min-w-0 flex-1 basis-[220px] gap-px">
        <b id={id} className="font-semibold">{title}</b>
        <small className="cb-faint text-[12.5px]">{desc}</small>
      </span>
      {children}
    </div>
  );
}

function PalettePicker({ value, onChange }: { value: CorbelPalette; onChange: (p: CorbelPalette) => void }) {
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  const onKey = (i: number) => (e: ReactKeyboardEvent<HTMLButtonElement>) => {
    const d = e.key === "ArrowRight" || e.key === "ArrowDown" ? 1 : e.key === "ArrowLeft" || e.key === "ArrowUp" ? -1 : 0;
    if (!d) return;
    e.preventDefault();
    const n = (i + d + PALETTE_OPTS.length) % PALETTE_OPTS.length;
    const opt = PALETTE_OPTS[n];
    if (!opt) return;
    onChange(opt.id);
    refs.current[n]?.focus();
  };
  return (
    <div role="radiogroup" aria-labelledby="cb-set-pal" className="grid w-full grid-cols-2 gap-2 sm:w-auto sm:grid-cols-4">
      {PALETTE_OPTS.map((p, i) => {
        const on = p.id === value;
        return (
          <button
            key={p.id}
            ref={(el) => { refs.current[i] = el; }}
            type="button"
            role="radio"
            aria-checked={on}
            tabIndex={on ? 0 : -1}
            onClick={() => onChange(p.id)}
            onKeyDown={onKey(i)}
            className={`relative flex items-center gap-2.5 rounded-[14px] p-2 pr-3.5 text-[13px] font-semibold transition-[background-color,box-shadow] duration-300 ${on ? "bg-[var(--cb-glass-3)] shadow-[inset_0_0_0_1.5px_var(--cb-text)]" : "bg-[var(--cb-glass-2)] shadow-[inset_0_0_0_1px_var(--cb-line-2)] hover:bg-[var(--cb-glass-3)]"}`}
          >
            <span aria-hidden="true" className="grid h-8 w-8 flex-none grid-cols-2 overflow-hidden rounded-[10px] shadow-[inset_0_0_0_1px_rgba(0,0,0,.08)]">
              {p.sw.map((c) => <i key={c} style={{ background: c }} />)}
            </span>
            {p.label}
            <AnimatePresence initial={false}>
              {on && (
                <motion.span
                  aria-hidden="true"
                  className="ml-auto grid h-[18px] w-[18px] place-items-center rounded-full bg-[var(--cb-pill)] text-[var(--cb-on-pill)]"
                  initial={{ opacity: 0, scale: 0.7 }}
                  animate={{ opacity: 1, scale: 1 }}
                  exit={{ opacity: 0, scale: 0.7 }}
                  transition={{ duration: 0.35, ease: CALM }}
                >
                  <Check size={11} strokeWidth={3} />
                </motion.span>
              )}
            </AnimatePresence>
          </button>
        );
      })}
    </div>
  );
}

const INPUT = "cb-input";

function SettingsView({ theme, palette, onTheme, onPalette, owner, store, onSave, toast, team }: {
  theme: CorbelTheme; palette: CorbelPalette;
  onTheme: (t: CorbelTheme, el?: HTMLElement | null) => void; onPalette: (p: CorbelPalette) => void;
  owner: string; store: string; onSave: (v: { name: string; store: string }) => void;
  toast: (t: string) => void; team: Member[];
}) {
  const [tab, setTab] = useState<SetTab>("profile");
  const seed = useCallback((): SetDraft => ({
    name: owner, email: "mara@corbelsupply.co", store, currency: "USD", timezone: "America/New_York",
    notify: { orders: true, stock: true, messages: true, weekly: true, marketing: false },
    shops: {
      main: { street: "118 Main Street", city: "Beacon, NY 12508", hours: "Mon–Sat, 10 AM – 6 PM" },
      harbor: { street: "4 Harbor Walk", city: "Cold Spring, NY 10516", hours: "Wed–Sun, 11 AM – 7 PM" },
    },
  }), [owner, store]);
  const [saved, setSaved] = useState<SetDraft>(seed);
  const [draft, setDraft] = useState<SetDraft>(seed);
  const [errs, setErrs] = useState<{ email?: string; store?: string }>({});
  /* a new name or store from outside (the props) resets both copies */
  useEffect(() => {
    setSaved((s) => ({ ...s, name: owner, store }));
    setDraft((d) => ({ ...d, name: owner, store }));
  }, [owner, store]);
  const dirty = JSON.stringify(draft) !== JSON.stringify(saved);
  const set = <K extends keyof SetDraft>(k: K, v: SetDraft[K]) => setDraft((d) => ({ ...d, [k]: v }));
  const setShop = (k: "main" | "harbor", f: keyof Shop, v: string) => setDraft((d) => ({ ...d, shops: { ...d.shops, [k]: { ...d.shops[k], [f]: v } } }));

  const save = () => {
    const e: { email?: string; store?: string } = {};
    if (!EMAIL_RE.test(draft.email.trim())) e.email = "Enter an email like name@shop.com";
    if (!draft.store.trim()) e.store = "Your store needs a name";
    setErrs(e);
    if (e.email || e.store) {
      const go = e.email ? "profile" : "store";
      setTab(go);
      toast("Check the highlighted field");
      window.setTimeout(() => document.getElementById(e.email ? "cb-set-email" : "cb-set-store")?.focus(), 80);
      return;
    }
    const next = { ...draft, name: draft.name.trim() || saved.name, email: draft.email.trim(), store: draft.store.trim() };
    setSaved(next);
    setDraft(next);
    onSave({ name: next.name, store: next.store });
    toast("Settings saved");
  };
  const discard = () => { setDraft(saved); setErrs({}); toast("Changes discarded"); };

  /* team: acts at once */
  const [mates, setMates] = useState<Mate[]>(() => [
    { name: owner, email: "mara@corbelsupply.co", role: "Owner", hue: 206 },
    ...team.slice(1).map((m, i) => ({ name: m.name, email: `${m.name.split(" ")[0]?.toLowerCase() ?? "team"}@corbelsupply.co`, role: ROLES[[1, 2, 3, 4][i] ?? 5] ?? "Viewer", hue: m.hue })),
  ]);
  useEffect(() => { setMates((ms) => ms.map((m, i) => (i === 0 ? { ...m, name: owner } : m))); }, [owner]);
  const [invite, setInvite] = useState({ email: "", role: "Support" });
  const [invErr, setInvErr] = useState<string | null>(null);
  const SEATS = 10;
  const sendInvite = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const v = invite.email.trim().toLowerCase();
    const msg = !EMAIL_RE.test(v) ? "Enter an email like name@shop.com" : mates.some((m) => m.email.toLowerCase() === v) ? "That person is already on the team" : mates.length >= SEATS ? `Your plan has ${SEATS} seats` : null;
    setInvErr(msg);
    if (msg) return;
    setMates((ms) => [...ms, { name: v, email: v, role: invite.role, hue: 40 + ms.length * 47, pending: true }]);
    setInvite({ email: "", role: "Support" });
    toast(`Invite sent to ${v}`);
  };
  const pending = mates.filter((m) => m.pending).length;

  return (
    <div className="grid gap-4 pb-2">
      <div className="cb-noscroll -mx-1 overflow-x-auto px-1 py-0.5">
        <Segmented<SetTab> items={SET_TABS} value={tab} onChange={setTab} label="Settings sections" tabs />
      </div>
      <AnimatePresence mode="wait" initial={false}>
        <motion.div
          key={tab}
          role="tabpanel"
          aria-label={SET_TABS.find((t) => t.id === tab)?.label}
          className="grid gap-4"
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -6, transition: { duration: 0.18 } }}
          transition={{ duration: 0.45, ease: CALM }}
        >
          {tab === "profile" && (
            <>
              <SetCard i={0} title="Your profile" sub="How you appear to your team and on order notes.">
                <div className="flex items-center gap-3.5">
                  <Avatar m={{ initials: initialsOf(draft.name) || "MR", name: draft.name, hue: 206 }} size={56} />
                  <span className="grid min-w-0"><b className="truncate text-[16px] font-semibold">{draft.name || " "}</b><small className="cb-faint text-[12.5px]">Owner · {saved.store}</small></span>
                </div>
                <div className="grid gap-3.5 sm:grid-cols-2">
                  <Field label="Full name"><input className={INPUT} value={draft.name} maxLength={60} autoComplete="name" onChange={(e) => set("name", e.target.value)} /></Field>
                  <Field label="Email" err={errs.email}>
                    <input id="cb-set-email" className={INPUT} type="email" value={draft.email} autoComplete="email" aria-invalid={!!errs.email}
                      onChange={(e) => { set("email", e.target.value); if (errs.email && EMAIL_RE.test(e.target.value.trim())) setErrs((x) => ({ ...x, email: undefined })); }} />
                  </Field>
                  <Field label="Role" hint="Only another owner can change this."><input className={`${INPUT} cb-muted`} value="Owner" readOnly aria-readonly="true" /></Field>
                </div>
              </SetCard>
              <SetCard i={1} title="Appearance" sub="Applies straight away, on this device.">
                <Row title="Theme" desc="Dark is easier on the eyes in the evening.">
                  <Segmented<CorbelTheme>
                    items={[{ id: "light", label: "Light" }, { id: "dark", label: "Dark" }]}
                    value={theme}
                    label="Theme"
                    onChange={(t) => onTheme(t, document.activeElement instanceof HTMLElement ? document.activeElement : null)}
                  />
                </Row>
                <div className="border-t border-[var(--cb-line)] pt-4">
                  <Row id="cb-set-pal" title="Colour" desc="Black and white by default. Status colours keep their meaning in every palette.">
                    <PalettePicker value={palette} onChange={onPalette} />
                  </Row>
                </div>
              </SetCard>
            </>
          )}

          {tab === "store" && (
            <>
              <SetCard i={0} title="Store details" sub="Shown on receipts, invoices and the top bar.">
                <div className="grid gap-3.5 sm:grid-cols-2">
                  <Field label="Store name" err={errs.store} wide>
                    <input id="cb-set-store" className={INPUT} value={draft.store} maxLength={40} aria-invalid={!!errs.store}
                      onChange={(e) => { set("store", e.target.value); if (errs.store && e.target.value.trim()) setErrs((x) => ({ ...x, store: undefined })); }} />
                  </Field>
                  <Field label="Currency">
                    <select className={INPUT} value={draft.currency} onChange={(e) => set("currency", e.target.value)}>
                      <option value="USD">US dollar (USD)</option><option value="EUR">Euro (EUR)</option><option value="GBP">British pound (GBP)</option>
                    </select>
                  </Field>
                  <Field label="Time zone">
                    <select className={INPUT} value={draft.timezone} onChange={(e) => set("timezone", e.target.value)}>
                      {ZONES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
                    </select>
                  </Field>
                </div>
              </SetCard>
              <SetCard i={1} title="Shops" sub="Where customers collect orders and walk in.">
                <div className="grid gap-4 md:grid-cols-2">
                  {([["main", "Main St shop"], ["harbor", "Harbor shop"]] as const).map(([k, name]) => (
                    <fieldset key={k} className="grid min-w-0 gap-3 rounded-[16px] bg-[var(--cb-glass-2)] p-3.5 shadow-[inset_0_0_0_1px_var(--cb-line)]">
                      <legend className="sr-only">{name}</legend>
                      <b className="flex items-center gap-2 text-[14px] font-semibold"><Store size={16} aria-hidden="true" className="cb-muted" />{name}</b>
                      <Field label="Street address"><input className={INPUT} value={draft.shops[k].street} onChange={(e) => setShop(k, "street", e.target.value)} /></Field>
                      <Field label="Town and ZIP"><input className={INPUT} value={draft.shops[k].city} onChange={(e) => setShop(k, "city", e.target.value)} /></Field>
                      <Field label="Opening hours"><input className={INPUT} value={draft.shops[k].hours} onChange={(e) => setShop(k, "hours", e.target.value)} /></Field>
                    </fieldset>
                  ))}
                </div>
              </SetCard>
            </>
          )}

          {tab === "notifications" && (
            <SetCard i={0} title="Email me about" sub="Sent to the email on your profile.">
              <ul className="m-0 grid list-none p-0">
                {NOTIFY.map((n) => (
                  <li key={n.id} className="border-b border-[var(--cb-line)] py-3.5 first:pt-0 last:border-b-0 last:pb-0">
                    <Row title={n.label} desc={n.desc}>
                      <Switch on={draft.notify[n.id]} label={n.label} onChange={(v) => set("notify", { ...draft.notify, [n.id]: v })} />
                    </Row>
                  </li>
                ))}
              </ul>
            </SetCard>
          )}

          {tab === "team" && (
            <SetCard i={0} title="Team" sub={`${mates.length} of ${SEATS} seats used · ${pending} pending`}>
              <div className="cb-well h-2 overflow-hidden rounded-full" role="img" aria-label={`${mates.length} of ${SEATS} seats used`}>
                <motion.span className="block h-full origin-left rounded-full bg-[var(--cb-primary)]" initial={{ scaleX: 0 }} animate={{ scaleX: mates.length / SEATS }} transition={{ duration: 0.8, ease: CALM }} />
              </div>
              <form onSubmit={sendInvite} noValidate className="grid gap-2.5 sm:grid-cols-[minmax(0,1fr)_minmax(0,180px)_auto] sm:items-start">
                <Field label="Invite by email" err={invErr}>
                  <input className={INPUT} type="email" placeholder="name@corbelsupply.co" value={invite.email} aria-invalid={!!invErr} autoComplete="off" onChange={(e) => { setInvite((x) => ({ ...x, email: e.target.value })); if (invErr) setInvErr(null); }} />
                </Field>
                <Field label="Role">
                  <select className={INPUT} value={invite.role} onChange={(e) => setInvite((x) => ({ ...x, role: e.target.value }))}>
                    {ROLES.map((r) => <option key={r}>{r}</option>)}
                  </select>
                </Field>
                <button type="submit" className="cb-btn cb-btn-ink sm:mt-[25px]"><Plus size={16} aria-hidden="true" />Invite</button>
              </form>
              <ul className="m-0 grid list-none gap-0 p-0">
                <AnimatePresence initial={false}>
                  {mates.map((m, i) => {
                    const you = i === 0;
                    return (
                      <motion.li
                        key={m.email}
                        layout
                        className="flex flex-wrap items-center gap-3 border-b border-[var(--cb-line)] py-3 last:border-b-0"
                        initial={{ opacity: 0, y: 8 }}
                        animate={{ opacity: 1, y: 0 }}
                        exit={{ opacity: 0, transition: { duration: 0.2 } }}
                        transition={{ duration: 0.45, ease: CALM }}
                      >
                        {m.pending
                          ? <span className="cb-well grid h-9 w-9 flex-none place-items-center rounded-full" aria-hidden="true"><Mail size={16} /></span>
                          : <Avatar m={{ initials: initialsOf(m.name) || "MR", name: m.name, hue: m.hue }} size={36} />}
                        <span className="grid min-w-0 flex-1 basis-[160px]">
                          <b className="truncate font-semibold">{m.pending ? m.email : m.name}{you ? <span className="cb-well ml-2 rounded-full px-2 py-0.5 text-[11px]">You</span> : null}</b>
                          <small className="cb-faint truncate text-[12.5px]">{m.pending ? "Invite pending" : m.email}</small>
                        </span>
                        {you ? (
                          <span className="cb-muted text-[13px] font-semibold">Owner</span>
                        ) : (
                          <span className="flex items-center gap-1.5">
                            <label>
                              <span className="sr-only">Role for {m.name}</span>
                              <select className={`${INPUT} h-9 w-[150px] text-[13px]`} value={m.role} onChange={(e) => { const r = e.target.value; setMates((ms) => ms.map((x) => (x.email === m.email ? { ...x, role: r } : x))); toast(`${m.pending ? m.email : m.name} is now ${r}`); }}>
                                {ROLES.map((r) => <option key={r}>{r}</option>)}
                              </select>
                            </label>
                            <button type="button" aria-label={m.pending ? `Cancel invite for ${m.email}` : `Remove ${m.name}`} onClick={() => { setMates((ms) => ms.filter((x) => x.email !== m.email)); toast(m.pending ? "Invite cancelled" : `${m.name} removed`); }} className="cb-muted grid h-9 w-9 place-items-center rounded-full hover:bg-[var(--cb-well)] hover:text-[var(--cb-text)]">
                              <X size={16} aria-hidden="true" />
                            </button>
                          </span>
                        )}
                      </motion.li>
                    );
                  })}
                </AnimatePresence>
              </ul>
            </SetCard>
          )}
        </motion.div>
      </AnimatePresence>

      {/* the save bar: rises while the draft differs */}
      <AnimatePresence>
        {dirty && (
          <motion.div
            role="region"
            aria-label="Unsaved changes"
            className="cb-float sticky bottom-[96px] z-20 flex items-center gap-2 rounded-full p-1.5 pl-4 lg:bottom-3"
            initial={{ opacity: 0, y: 40 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: 30, transition: { duration: 0.25 } }}
            transition={{ duration: 0.5, ease: CALM }}
          >
            <span className="min-w-0 flex-1 truncate text-[13.5px] font-semibold">You have unsaved changes</span>
            <button type="button" className="cb-btn cb-btn-ghost cb-btn-sm" onClick={discard}>Discard</button>
            <button type="button" className="cb-btn cb-btn-ink cb-btn-sm" onClick={save}>Save</button>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

/* =========================================================================
   The nav: every page the full template has, in its order
   ========================================================================= */
type View =
  | "dashboard" | "orders" | "products" | "customers" | "feedback" | "messages" | "email"
  | "analytics" | "automations" | "integrations" | "workspace" | "settings" | "help";
type FullView = Exclude<View, "dashboard" | "orders" | "settings">;

interface NavItem { id: View; label: string; icon: LucideIcon; full?: boolean }
/** Labels and icons as the template names them. */
const PAGES: Record<View, NavItem> = {
  dashboard: { id: "dashboard", label: "Dashboard", icon: LayoutGrid },
  orders: { id: "orders", label: "Orders", icon: ShoppingCart },
  products: { id: "products", label: "Products", icon: Package, full: true },
  customers: { id: "customers", label: "Customers", icon: Users, full: true },
  feedback: { id: "feedback", label: "Feedback", icon: MessageSquareHeart, full: true },
  messages: { id: "messages", label: "Messages", icon: MessageSquare, full: true },
  email: { id: "email", label: "Email", icon: Mail, full: true },
  analytics: { id: "analytics", label: "Analytics", icon: ChartColumn, full: true },
  automations: { id: "automations", label: "Automations", icon: Zap, full: true },
  integrations: { id: "integrations", label: "Integrations", icon: Plug, full: true },
  workspace: { id: "workspace", label: "Workspace", icon: Kanban, full: true },
  settings: { id: "settings", label: "Settings", icon: Settings },
  help: { id: "help", label: "Help center", icon: CircleHelp, full: true },
};
const isFull = (v: View): v is FullView => PAGES[v].full === true;
const TITLES: Record<View, string> = Object.fromEntries(Object.values(PAGES).map((p) => [p.id, p.label])) as Record<View, string>;

/** The seven tabs across the top, in the template's order. */
type TabId = "dashboard" | "orders" | "products" | "customers" | "messages" | "analytics" | "automations";
const TABS: TabId[] = ["dashboard", "orders", "products", "customers", "messages", "analytics", "automations"];
/** Three tabs hold a group of pages: the tab stays lit for each, and a glass row of them opens by the title. */
const SUBS: Partial<Record<TabId, { id: View; label: string }[]>> = {
  customers: [{ id: "customers", label: "Customers" }, { id: "feedback", label: "Feedback" }],
  messages: [{ id: "messages", label: "Inbox" }, { id: "email", label: "Email" }],
  automations: [{ id: "automations", label: "Automations" }, { id: "integrations", label: "Integrations" }],
};
const GROUP_OF: Partial<Record<View, TabId>> = { feedback: "customers", email: "messages", integrations: "automations" };
const tabOf = (v: View): TabId | null => GROUP_OF[v] ?? (TABS.includes(v as TabId) ? (v as TabId) : null);
/** Tabs shown before the More menu while the top bar is narrower than 1440px. */
const TABS_NARROW = 4;

/** The phone's More sheet: the template's two navs, grouped pages indented under their tab. */
const PHONE_MORE: { id: string; label: string; items: { id: View; sub?: boolean }[] }[] = [
  {
    id: "primary",
    label: "Pages",
    items: [
      { id: "products" }, { id: "customers" }, { id: "feedback", sub: true }, { id: "messages" }, { id: "email", sub: true },
      { id: "analytics" }, { id: "automations" }, { id: "integrations", sub: true },
    ],
  },
  { id: "tools", label: "Workspace and tools", items: [{ id: "workspace" }, { id: "settings" }, { id: "help" }] },
];

function useMedia(query: string) {
  const [on, setOn] = useState(false);
  useEffect(() => {
    const mq = window.matchMedia(query);
    const sync = () => setOn(mq.matches);
    sync();
    mq.addEventListener("change", sync);
    return () => mq.removeEventListener("change", sync);
  }, [query]);
  return on;
}

/* =========================================================================
   Full-template pages: what each holds, and a skeleton of its layout
   ========================================================================= */
/** Taken from the template's own pages (src/pages/*.ts). */
const FULL: Record<FullView, string[]> = {
  products: [
    "A strip of catalogue figures: stock value at cost, low stock, out of stock and average margin.",
    "Every product as a card or a table row, with search by name or SKU, category and status filters and five sorts.",
    "A product opens a side sheet with its numbers, a stock stepper, a 30-day sales line and its status.",
    "Stock meters show how many days of cover are left at the last 30 days' pace.",
  ],
  customers: [
    "A segment row, All, VIP, Wholesale, New and Subscribers, that also drives the four figures above the table.",
    "Customers, new this month, repeat rate and average lifetime value for the chosen segment.",
    "A table with search by name, email or city, ten sorts, CSV export and Add customer.",
    "A profile for each customer: about, monthly spend, order history, a private note and their conversations.",
  ],
  feedback: [
    "A form with Idea, Problem or Praise, a 1–5 star rating, the area, a message with a live count and an optional screenshot.",
    "Send wakes up once a rating, an area and ten characters are in, then a thank-you check draws itself.",
    "Your feedback lists each note you sent as In review, Planned or Shipped.",
    "Top requests from other shops, which you can upvote.",
  ],
  messages: [
    "Three panes on a wide screen: the inbox, the conversation and the customer.",
    "Threads from website chat, email and Instagram, filtered by all, unread or done.",
    "Quick replies, stars, tags and mark as unread, and the customer types back after you send.",
    "The customer pane shows their contact details, a note and their recent orders.",
  ],
  email: [
    "Subscribers, average open rate, average click rate and email revenue over 30 days.",
    "Newsletter campaigns filtered by Sent, Scheduled and Drafts, with search and New campaign.",
    "A campaign opens a sheet with a rendered preview of the email and its results as two rings.",
    "Drafts can be edited, scheduled, sent or deleted, and any campaign duplicated or test-sent.",
  ],
  analytics: [
    "Revenue, orders, average order value, conversion and returning customers against the period before.",
    "Ranges of 7, 30 and 90 days or 12 months, for all channels, online or in store.",
    "Revenue over time, online vs in store, the conversion funnel and traffic sources.",
    "When people buy, by weekday and hour, and the top products.",
  ],
  automations: [
    "Active automations, runs in 30 days, revenue influenced and conversions at a glance.",
    "A card per automation with an on/off switch, a mini flow preview, runs, conversion and when it was edited.",
    "A builder for each flow: a node graph of triggers, waits, emails, conditions, tags and tasks, edited in place.",
    "Templates to start from, such as Post-purchase thank-you and Win-back after 90 days.",
  ],
  integrations: [
    "A header that counts the connected apps, with a meter and a row of their tiles.",
    "Twelve apps for payments, point of sale, shipping, accounting, marketing and support, with category chips and search.",
    "Connect lists the permissions an app needs, syncs it and flips its card to Connected.",
    "Manage syncs an app now or disconnects it.",
  ],
  workspace: [
    "A board per project, such as Spring Launch and Retail Plan, with its brief, due date and a ring for the share of cards done.",
    "Four columns, To do, In progress, Review and Done: drag cards between them, or move them from a card's menu with the keyboard.",
    "Each card shows its tag, assignee, checklist progress, comments and a due date that turns amber when close and red when late.",
    "Show one teammate's cards, add a card to any column, and open a card to tick off its checklist.",
  ],
  help: [
    "One search box filters the articles and the FAQ as you type, with the matches marked.",
    "Six topic cards, from Getting started to Integrations, and a frequently asked questions accordion.",
    "Contact support and the system status with 90-day uptime bars.",
    "Each article is a readable page with steps, a tip, Was this helpful? and related articles.",
  ],
};

function Blk({ children, className = "" }: { children?: ReactNode; className?: string }) {
  return <div className={`relative min-w-0 rounded-[16px] bg-[var(--cb-glass-2)] shadow-[inset_0_0_0_1px_var(--cb-line)] ${className}`}>{children}</div>;
}
function Bone({ className = "" }: { className?: string }) {
  return <span className={`block rounded-full bg-[var(--cb-line-2)] ${className}`} />;
}
/** A darker bone for a figure. */
const VAL = "bg-[color-mix(in_srgb,var(--cb-text)_42%,transparent)]";
const INK = "bg-[var(--cb-pill)]";
const HUES = [210, 35, 190, 120, 45, 330, 160, 12];
const hue = (h: number) => ({ ["--h" as string]: String(h) }) as CSSProperties;

function SkPills({ n, first = 48, w = 64, hideFrom = 99 }: { n: number; first?: number; w?: number; hideFrom?: number }) {
  return (
    <span className="flex gap-1 rounded-full bg-[var(--cb-glass-2)] p-1 shadow-[inset_0_0_0_1px_var(--cb-line)]">
      {Array.from({ length: n }, (_, i) => (
        <span key={i} className={`h-6 rounded-full ${i === 0 ? INK : "bg-[var(--cb-line)]"} ${i >= hideFrom ? "hidden sm:block" : ""}`} style={{ width: i === 0 ? first : w }} />
      ))}
    </span>
  );
}

function SkStats({ meter = false }: { meter?: boolean }) {
  return (
    <Blk className="grid grid-cols-2 sm:grid-cols-4">
      {[0, 1, 2, 3].map((i) => (
        <div key={i} className={`grid gap-2 p-3 ${i % 2 ? "border-l border-[var(--cb-line)]" : ""} ${i > 1 ? "border-t border-[var(--cb-line)] sm:border-t-0" : ""} ${i === 2 ? "sm:border-l" : ""}`}>
          <Bone className="h-2 w-3/5" />
          <Bone className={`h-4 w-2/5 ${VAL}`} />
          {meter && i === 3 ? (
            <span className="cb-well h-1.5 overflow-hidden rounded-full"><span className="block h-full w-[62%] rounded-full bg-[var(--cb-c1)]" /></span>
          ) : (
            <Bone className="h-1.5 w-4/5" />
          )}
        </div>
      ))}
    </Blk>
  );
}

function SkSearch({ className = "" }: { className?: string }) {
  return (
    <span className={`flex h-9 items-center gap-2 rounded-full bg-[var(--cb-glass-2)] px-3 shadow-[inset_0_0_0_1px_var(--cb-line-2)] ${className}`}>
      <span className="h-3.5 w-3.5 flex-none rounded-full shadow-[inset_0_0_0_1.5px_var(--cb-line-2)]" />
      <Bone className="h-2 flex-1" />
    </span>
  );
}

function Ring({ v }: { v: number }) {
  return (
    <svg viewBox="0 0 24 24" className="h-6 w-6 flex-none -rotate-90">
      <circle cx="12" cy="12" r="9" fill="none" strokeWidth="3.5" style={{ stroke: "var(--cb-line)" }} />
      <circle cx="12" cy="12" r="9" fill="none" strokeWidth="3.5" strokeLinecap="round" pathLength={100} strokeDasharray={`${v} 100`} style={{ stroke: "var(--cb-c1)" }} />
    </svg>
  );
}

function ProductsSketch() {
  const show = (i: number) => (i < 4 ? "flex" : i < 6 ? "hidden sm:flex" : "hidden 2xl:flex");
  return (
    <div className="flex flex-1 flex-col gap-2.5">
      <SkStats meter />
      <div className="flex items-center gap-2">
        <SkSearch className="w-full max-w-[220px]" />
        <span className="hidden h-9 w-24 rounded-full bg-[var(--cb-glass-2)] shadow-[inset_0_0_0_1px_var(--cb-line-2)] sm:block" />
        <span className="hidden h-9 w-24 rounded-full bg-[var(--cb-glass-2)] shadow-[inset_0_0_0_1px_var(--cb-line-2)] md:block" />
        <span className="ml-auto flex gap-1 rounded-full bg-[var(--cb-well)] p-1"><span className={`h-7 w-8 rounded-full ${INK}`} /><span className="h-7 w-8 rounded-full" /></span>
      </div>
      <div className="grid flex-1 auto-rows-fr grid-cols-2 gap-2.5 sm:grid-cols-3 2xl:grid-cols-4">
        {HUES.map((h, i) => (
          <Blk key={h} className={`${show(i)} flex-col p-2.5`}>
            <span className="cb-thumb min-h-[52px] w-full flex-1 rounded-[12px]" style={hue(h)} />
            <Bone className="mt-2.5 h-2.5 w-3/4" />
            <span className="mt-2 flex items-center justify-between gap-2"><Bone className={`h-2.5 w-1/3 ${VAL}`} /><Bone className="h-2 w-1/4" /></span>
            <span className="cb-well mt-2.5 h-1.5 overflow-hidden rounded-full">
              <span className="block h-full rounded-full" style={{ width: `${[78, 34, 92, 12, 60, 46, 84, 25][i]}%`, background: i === 3 || i === 7 ? "var(--cb-c4)" : i === 1 ? "var(--cb-c5)" : "var(--cb-c3)" }} />
            </span>
          </Blk>
        ))}
      </div>
    </div>
  );
}

function CustomersSketch() {
  const tags = ["var(--cb-sea-soft)", "var(--cb-warn-soft)", "var(--cb-up-soft)", "var(--cb-primary-soft)"];
  return (
    <div className="flex flex-1 flex-col gap-2.5">
      <div className="flex"><SkPills n={5} first={40} w={70} hideFrom={3} /></div>
      <SkStats />
      <Blk className="flex flex-1 flex-col p-3">
        <div className="flex items-center gap-2">
          <Bone className={`h-3 w-28 ${VAL}`} />
          <SkSearch className="ml-auto hidden w-40 sm:flex" />
          <span className="h-9 w-24 rounded-full bg-[var(--cb-glass-2)] shadow-[inset_0_0_0_1px_var(--cb-line-2)]" />
        </div>
        <div className="mt-3 grid flex-1 content-evenly gap-2">
          {[206, 162, 12, 181, 330, 45, 120].map((h, i) => (
            <span key={h} className={`flex items-center gap-3 border-t border-[var(--cb-line)] pt-2 ${i > 4 ? "hidden sm:flex" : ""}`}>
              <span className="cb-av h-8 w-8" style={hue(h)} />
              <span className="grid flex-1 gap-1.5"><Bone className="h-2.5 w-2/5" /><Bone className="h-2 w-3/5" /></span>
              <span className="hidden h-5 w-16 rounded-full sm:block" style={{ background: tags[i % 4] }} />
              <Bone className={`h-2.5 w-12 ${VAL}`} />
            </span>
          ))}
        </div>
      </Blk>
    </div>
  );
}

function Stars({ n }: { n: number }) {
  return (
    <span className="flex gap-1">
      {[0, 1, 2, 3, 4].map((i) => (
        <svg key={i} viewBox="0 0 24 24" className="h-6 w-6">
          <path d="M12 3.5l2.6 5.3 5.9.9-4.3 4.1 1 5.8L12 16.9l-5.2 2.7 1-5.8-4.3-4.1 5.9-.9z" strokeWidth="1.6" strokeLinejoin="round" style={{ fill: i < n ? "var(--cb-c5)" : "transparent", stroke: i < n ? "var(--cb-c5)" : "var(--cb-line-2)" }} />
        </svg>
      ))}
    </span>
  );
}

function FeedbackSketch() {
  const status = ["var(--cb-primary-soft)", "var(--cb-warn-soft)", "var(--cb-up-soft)"];
  return (
    <div className="grid flex-1 gap-2.5 sm:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
      <Blk className="flex flex-col gap-3 p-4">
        <Bone className={`h-3 w-1/3 ${VAL}`} />
        <div className="flex"><SkPills n={3} first={56} w={64} /></div>
        <Stars n={4} />
        <span className="h-9 rounded-[12px] bg-[var(--cb-well)]" />
        <span className="cb-well flex min-h-[96px] flex-1 flex-col justify-between rounded-[12px] p-3">
          <span className="grid gap-2"><Bone className="h-2 w-4/5" /><Bone className="h-2 w-3/5" /></span>
          <Bone className="h-1.5 w-12 self-end" />
        </span>
        <div className="flex items-center gap-2">
          <span className="h-9 w-28 rounded-[12px] border-[1.5px] border-dashed border-[var(--cb-line-2)]" />
          <span className={`ml-auto h-9 w-32 rounded-full ${INK}`} />
        </div>
      </Blk>
      <div className="grid auto-rows-fr gap-2.5">
        <Blk className="flex flex-col p-3.5">
          <Bone className={`h-2.5 w-1/3 ${VAL}`} />
          <div className="mt-2 grid flex-1 content-evenly gap-2">
            {[0, 1, 2].map((i) => (
              <span key={i} className="flex items-center gap-2.5 border-t border-[var(--cb-line)] pt-2">
                <span className="cb-well h-7 w-7 flex-none rounded-full" />
                <span className="grid flex-1 gap-1.5"><Bone className="h-2 w-4/5" /><Bone className="h-1.5 w-2/5" /></span>
                <span className="h-5 w-14 rounded-full" style={{ background: status[i] }} />
              </span>
            ))}
          </div>
        </Blk>
        <Blk className="flex flex-col p-3.5">
          <Bone className={`h-2.5 w-1/3 ${VAL}`} />
          <div className="mt-2 grid flex-1 content-evenly gap-2">
            {[143, 128, 96, 71].map((v, i) => (
              <span key={v} className={`flex items-center gap-2.5 ${i > 2 ? "hidden sm:flex" : ""}`}>
                <span className={`grid h-10 w-10 flex-none place-items-center rounded-[11px] ${i === 0 ? `${INK}` : "cb-well"}`}>
                  <span className={`h-1.5 w-4 rounded-full ${i === 0 ? "bg-[var(--cb-on-pill)] opacity-70" : "bg-[var(--cb-line-2)]"}`} />
                </span>
                <span className="grid flex-1 gap-1.5"><Bone className="h-2 w-11/12" /><Bone className="h-1.5 w-1/3" /></span>
              </span>
            ))}
          </div>
        </Blk>
      </div>
    </div>
  );
}

function MessagesSketch() {
  return (
    <div className="grid flex-1 gap-2.5 sm:grid-cols-[minmax(0,0.9fr)_minmax(0,1.5fr)] xl:grid-cols-[minmax(0,1fr)_minmax(0,1.7fr)_minmax(0,0.9fr)]">
      <Blk className="flex flex-col p-2.5">
        <div className="flex items-center justify-between px-1"><Bone className={`h-3 w-14 ${VAL}`} /><span className="h-7 w-7 rounded-full bg-[var(--cb-well)]" /></div>
        <div className="mt-2.5 flex"><SkPills n={3} first={34} w={50} /></div>
        <div className="mt-2 grid flex-1 content-evenly gap-1">
          {[206, 162, 12, 181, 330, 45].map((h, i) => (
            <span key={h} className={`flex items-center gap-2.5 rounded-[12px] p-2 ${i === 0 ? "bg-[var(--cb-primary-soft)]" : ""} ${i > 4 ? "hidden sm:flex" : ""}`}>
              <span className="cb-av h-8 w-8" style={hue(h)} />
              <span className="grid flex-1 gap-1.5"><Bone className={`h-2 w-1/2 ${i < 2 ? VAL : ""}`} /><Bone className="h-1.5 w-4/5" /></span>
              {i < 2 ? <span className="h-2 w-2 flex-none rounded-full bg-[var(--cb-primary)]" /> : <Bone className="h-1.5 w-5" />}
            </span>
          ))}
        </div>
      </Blk>
      <Blk className="hidden flex-col p-3 sm:flex">
        <div className="flex items-center gap-2.5 border-b border-[var(--cb-line)] pb-2.5">
          <span className="cb-av h-9 w-9" style={hue(206)} />
          <span className="grid flex-1 gap-1.5"><Bone className={`h-2.5 w-1/3 ${VAL}`} /><Bone className="h-1.5 w-1/4" /></span>
          <span className="h-7 w-7 rounded-full bg-[var(--cb-well)]" /><span className="h-7 w-7 rounded-full bg-[var(--cb-well)]" />
        </div>
        <div className="flex flex-1 flex-col justify-evenly gap-2 py-3">
          {[[0, 62], [0, 44], [1, 56], [0, 38], [1, 48]].map(([me, w], i) => (
            <span key={i} className={`h-9 rounded-[16px] ${me ? `self-end ${INK} opacity-85` : "cb-well self-start"}`} style={{ width: `${w}%` }} />
          ))}
        </div>
        <div className="flex gap-1.5 pb-2">
          {[70, 88, 64].map((w) => <span key={w} className="h-6 rounded-full shadow-[inset_0_0_0_1px_var(--cb-line-2)]" style={{ width: w }} />)}
        </div>
        <span className="flex h-10 items-center rounded-full bg-[var(--cb-glass-2)] pl-4 pr-1 shadow-[inset_0_0_0_1px_var(--cb-line-2)]">
          <Bone className="h-2 w-1/3" /><span className={`ml-auto h-8 w-8 rounded-full ${INK}`} />
        </span>
      </Blk>
      <Blk className="hidden flex-col items-stretch p-3 xl:flex">
        <span className="cb-av mx-auto mt-1 h-12 w-12" style={hue(206)} />
        <Bone className={`mx-auto mt-2.5 h-2.5 w-1/2 ${VAL}`} />
        <Bone className="mx-auto mt-1.5 h-1.5 w-1/3" />
        <div className="mt-3 grid flex-1 content-evenly gap-2">
          {[0, 1, 2, 3, 4, 5].map((i) => (
            <span key={i} className={`grid gap-1.5 ${i % 2 ? "" : "border-t border-[var(--cb-line)] pt-2"}`}>
              <Bone className={`h-1.5 ${i % 2 ? "w-4/5" : "w-1/3"}`} />
              {i % 2 ? null : <Bone className="h-2 w-2/3" />}
            </span>
          ))}
        </div>
      </Blk>
    </div>
  );
}

function EmailSketch() {
  const st = ["var(--cb-up-soft)", "var(--cb-up-soft)", "var(--cb-primary-soft)", "var(--cb-well)", "var(--cb-up-soft)", "var(--cb-well)"];
  return (
    <div className="flex flex-1 flex-col gap-2.5">
      <SkStats />
      <div className="flex items-center gap-2">
        <SkPills n={4} first={36} w={60} hideFrom={3} />
        <SkSearch className="hidden w-40 md:flex" />
        <span className={`ml-auto h-9 w-28 rounded-full ${INK}`} />
      </div>
      <Blk className="flex flex-1 flex-col p-3">
        <Bone className={`h-3 w-24 ${VAL}`} />
        <div className="mt-2 grid flex-1 content-evenly gap-2">
          {[196, 35, 330, 120, 210, 160].map((h, i) => (
            <span key={h} className={`flex items-center gap-3 border-t border-[var(--cb-line)] pt-2 ${i > 4 ? "hidden sm:flex" : ""}`}>
              <span className="cb-thumb h-9 w-9 rounded-[11px]" style={hue(h)} />
              <span className="grid flex-1 gap-1.5"><Bone className="h-2.5 w-2/5" /><Bone className="h-1.5 w-3/5" /></span>
              <span className="hidden h-5 w-16 rounded-full sm:block" style={{ background: st[i] }} />
              <span className="hidden gap-1.5 md:flex">{i < 2 || i === 4 ? <><Ring v={[48, 41, 0, 0, 52][i] ?? 40} /><Ring v={[12, 9, 0, 0, 14][i] ?? 10} /></> : <span className="h-6 w-[54px]" />}</span>
              <Bone className={`h-2.5 w-12 ${VAL}`} />
            </span>
          ))}
        </div>
      </Blk>
    </div>
  );
}

function AnalyticsSketch() {
  const tones = ["cb-sky", "cb-mint", "cb-lemon", "cb-coral", ""];
  return (
    <div className="flex flex-1 flex-col gap-2.5">
      <div className="flex flex-wrap items-center gap-2"><SkPills n={4} first={34} w={38} /><SkPills n={3} first={30} w={50} hideFrom={2} /></div>
      <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-5">
        {tones.map((t, i) => {
          const cls = t ? `cb-tile ${t} relative min-w-0 rounded-[16px]` : "relative min-w-0 rounded-[16px] bg-[var(--cb-glass-2)] shadow-[inset_0_0_0_1px_var(--cb-line)]";
          return (
            <div key={i} className={`${cls} p-3 ${i === 4 ? "hidden sm:block" : ""}`}>
              <Bone className="h-2 w-3/5" />
              <Bone className={`mt-2.5 h-4 w-1/2 ${VAL}`} />
              <svg viewBox="0 0 100 24" preserveAspectRatio="none" className="mt-2.5 h-5 w-full">
                <path d={["M0 20 L20 14 L40 16 L60 8 L80 10 L100 3", "M0 16 L20 18 L40 10 L60 12 L80 6 L100 8", "M0 12 L20 10 L40 14 L60 6 L80 8 L100 4", "M0 6 L20 10 L40 8 L60 14 L80 12 L100 16", "M0 18 L20 12 L40 14 L60 9 L80 11 L100 6"][i]} fill="none" strokeWidth={2} vectorEffect="non-scaling-stroke" style={{ stroke: "var(--cb-text)", opacity: 0.55 }} />
              </svg>
            </div>
          );
        })}
      </div>
      <div className="grid flex-1 gap-2.5 sm:grid-cols-3">
        <Blk className="flex flex-col p-3 sm:col-span-2">
          <span className="flex items-center gap-2"><Bone className={`h-2.5 w-1/4 ${VAL}`} /><Bone className="ml-auto h-2 w-16" /></span>
          <svg viewBox="0 0 300 100" preserveAspectRatio="none" className="mt-3 min-h-[100px] w-full flex-1">
            <path d="M0 78 C40 70 60 44 100 52 S160 24 200 36 S260 12 300 20 V100 H0Z" style={{ fill: "var(--cb-hatch-bg)" }} />
            <path d="M0 70 C40 76 70 60 110 66 S170 52 210 58 S270 46 300 50" fill="none" strokeWidth={2} strokeDasharray="5 5" vectorEffect="non-scaling-stroke" style={{ stroke: "var(--cb-line-2)" }} />
            <path d="M0 78 C40 70 60 44 100 52 S160 24 200 36 S260 12 300 20" fill="none" strokeWidth={2.5} vectorEffect="non-scaling-stroke" style={{ stroke: "var(--cb-c1)" }} />
          </svg>
        </Blk>
        <Blk className="hidden place-items-center p-3 sm:grid">
          <span className="aspect-square w-[min(72%,170px)] rounded-full [mask:radial-gradient(circle,transparent_55%,#000_56%)]" style={{ background: "conic-gradient(var(--cb-c1) 0 58%,var(--cb-c2) 0 100%)" }} />
        </Blk>
      </div>
      <div className="grid flex-1 gap-2.5 sm:grid-cols-3">
        <Blk className="grid content-evenly gap-2 p-3">
          {[100, 64, 38, 21, 12].map((w) => (
            <span key={w} className="flex items-center gap-2">
              <span className="h-4 rounded-[6px] bg-[var(--cb-c1)]" style={{ width: `${w * 0.7}%`, opacity: 0.35 + w / 160 }} />
              <Bone className="h-1.5 w-6" />
            </span>
          ))}
        </Blk>
        <Blk className="hidden content-center p-3 sm:grid">
          <div className="grid grid-cols-8 gap-[3px]">
            {Array.from({ length: 56 }, (_, i) => {
              const l = (i * 37 + (i % 7) * 11) % 5;
              return <span key={i} className="aspect-square rounded-[4px]" style={{ background: `var(--cb-heat-${l})` }} />;
            })}
          </div>
        </Blk>
        <Blk className="hidden content-evenly gap-2 p-3 sm:grid">
          {[210, 35, 190, 120].map((h, i) => (
            <span key={h} className="flex items-center gap-2">
              <span className="cb-thumb h-6 w-6 rounded-[8px]" style={hue(h)} />
              <Bone className="h-2 flex-1" />
              <Bone className={`h-2 w-7 ${i === 0 ? VAL : ""}`} />
            </span>
          ))}
        </Blk>
      </div>
    </div>
  );
}

function AutomationsSketch() {
  const flows = [[0, 1, 2, 1, 2], [0, 2, 1, 3, 2, 4], [0, 1, 2], [0, 2, 1, 2]];
  const node = ["var(--cb-c1)", "var(--cb-c5)", "var(--cb-c2)", "var(--cb-c3)", "var(--cb-c4)"];
  return (
    <div className="flex flex-1 flex-col gap-2.5">
      <SkStats />
      <div className="grid flex-1 auto-rows-fr gap-2.5 sm:grid-cols-2">
        {flows.map((f, i) => (
          <Blk key={i} className={`${i > 1 ? "hidden sm:flex" : "flex"} flex-col p-3.5`}>
            <span className="flex items-start gap-2.5">
              <span className="cb-thumb h-9 w-9 rounded-[11px]" style={hue([208, 195, 328, 38][i] ?? 208)} />
              <span className="grid flex-1 gap-1.5 pt-0.5"><Bone className={`h-2.5 w-3/5 ${VAL}`} /><Bone className="h-1.5 w-4/5" /></span>
              <span className={`flex h-5 w-9 flex-none items-center rounded-full p-0.5 ${i === 2 ? "justify-start bg-[var(--cb-line-2)]" : `justify-end ${INK}`}`}>
                <span className={`h-4 w-4 rounded-full ${i === 2 ? "bg-[var(--cb-float)]" : "bg-[var(--cb-on-pill)]"}`} />
              </span>
            </span>
            <span className="flex min-h-[44px] flex-1 items-center py-3">
              {f.map((k, j) => (
                <span key={j} className="contents">
                  {j > 0 ? <span className="h-[2px] flex-1 bg-[var(--cb-line-2)]" /> : null}
                  <span className="h-6 w-6 flex-none rounded-[8px]" style={{ background: `color-mix(in srgb,${node[k] ?? node[0]} ${j === 0 ? 90 : 45}%,transparent)` }} />
                </span>
              ))}
            </span>
            <span className="grid grid-cols-3 gap-2 border-t border-dashed border-[var(--cb-line-2)] pt-2.5">
              {[0, 1, 2].map((c) => <span key={c} className="grid gap-1.5"><Bone className="h-1.5 w-3/4" /><Bone className={`h-2.5 w-1/2 ${VAL}`} /></span>)}
            </span>
          </Blk>
        ))}
      </div>
    </div>
  );
}

function IntegrationsSketch() {
  const show = (i: number) => (i < 3 ? "flex" : i === 3 ? "hidden sm:flex" : "hidden xl:flex");
  return (
    <div className="flex flex-1 flex-col gap-2.5">
      <Blk className="flex flex-wrap items-center gap-x-4 gap-y-3 p-3.5">
        <span className="grid gap-1.5"><Bone className={`h-5 w-14 ${VAL}`} /><Bone className="h-1.5 w-20" /></span>
        <span className="cb-well h-2 min-w-[120px] flex-1 overflow-hidden rounded-full"><span className="block h-full w-5/12 rounded-full bg-[var(--cb-c1)]" /></span>
        <span className="flex">
          {[210, 160, 30, 181, 45].map((h, i) => <span key={h} className="cb-thumb -ml-1.5 h-7 w-7 rounded-[9px] shadow-[0_0_0_2px_var(--cb-float)] first:ml-0" style={{ ...hue(h), zIndex: 5 - i }} />)}
        </span>
      </Blk>
      <div className="flex gap-1.5 overflow-hidden">
        {[34, 70, 86, 70, 80, 72, 62].map((w, i) => (
          <span key={i} className={`h-7 flex-none rounded-full ${i === 0 ? INK : "bg-[var(--cb-glass-2)] shadow-[inset_0_0_0_1px_var(--cb-line-2)]"} ${i > 3 ? "hidden md:block" : ""}`} style={{ width: w }} />
        ))}
      </div>
      <div className="grid flex-1 auto-rows-fr gap-2.5 sm:grid-cols-2 xl:grid-cols-3">
        {[210, 160, 30, 140, 181, 350].map((h, i) => {
          const on = i === 0 || i === 1 || i === 4;
          return (
            <Blk key={h} className={`${show(i)} flex-col p-3.5`}>
              <span className="flex items-center gap-2.5">
                <span className="cb-thumb h-10 w-10 rounded-[12px]" style={hue(h)} />
                <span className="grid flex-1 gap-1.5"><Bone className={`h-2.5 w-1/2 ${VAL}`} /><Bone className="h-1.5 w-1/3" /></span>
                {on ? <span className="h-5 w-[72px] rounded-full bg-[var(--cb-up-soft)]" /> : null}
              </span>
              <span className="mt-3 grid flex-1 content-start gap-1.5"><Bone className="h-2 w-full" /><Bone className="h-2 w-2/3" /></span>
              <span className="mt-3 flex items-center justify-between gap-2 border-t border-[var(--cb-line)] pt-2.5">
                <Bone className="h-1.5 w-1/3" />
                <span className={`h-8 w-20 rounded-full ${on ? "bg-[var(--cb-glass-2)] shadow-[inset_0_0_0_1px_var(--cb-line-2)]" : INK}`} />
              </span>
            </Blk>
          );
        })}
      </div>
    </div>
  );
}

function HelpSketch() {
  return (
    <div className="flex flex-1 flex-col gap-2.5">
      <div className="cb-ocean grid gap-2.5 p-4">
        <Bone className="h-4 w-2/5 bg-[var(--cb-text)] opacity-80" />
        <Bone className="h-2 w-1/2" />
        <span className="mt-1 flex h-10 items-center gap-2 rounded-full bg-white/90 px-3.5 [.cb[data-theme=dark]_&]:bg-white/15">
          <span className="h-3.5 w-3.5 rounded-full shadow-[inset_0_0_0_1.5px_rgba(20,32,42,.35)] [.cb[data-theme=dark]_&]:shadow-[inset_0_0_0_1.5px_rgba(255,255,255,.4)]" />
          <span className="h-2 w-1/3 rounded-full bg-[rgba(20,32,42,.2)] [.cb[data-theme=dark]_&]:bg-white/25" />
        </span>
      </div>
      <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3">
        {[208, 30, 45, 190, 160, 330].map((h, i) => (
          <Blk key={h} className={`flex items-center gap-2.5 p-2.5 ${i > 3 ? "max-sm:hidden" : ""}`}>
            <span className="cb-thumb h-8 w-8 rounded-[10px]" style={hue(h)} />
            <span className="grid flex-1 gap-1.5"><Bone className="h-2 w-4/5" /><Bone className="h-1.5 w-1/2" /></span>
          </Blk>
        ))}
      </div>
      <div className="grid flex-1 gap-2.5 sm:grid-cols-3">
        <Blk className="flex flex-col p-3.5 sm:col-span-2">
          <Bone className={`h-2.5 w-1/3 ${VAL}`} />
          <div className="mt-2 grid flex-1 content-evenly gap-2">
            {[78, 64, 84, 58, 70, 62].map((w, i) => (
              <span key={w} className={`flex items-center gap-3 border-t border-[var(--cb-line)] pt-2 ${i > 3 ? "hidden sm:flex" : ""}`}>
                <span className="h-2.5 rounded-full bg-[var(--cb-line-2)]" style={{ width: `${w}%` }} />
                <span className="ml-auto h-6 w-6 flex-none rounded-full bg-[var(--cb-well)]" />
              </span>
            ))}
          </div>
        </Blk>
        <div className="hidden grid-rows-[auto_1fr] gap-2.5 sm:grid">
          <Blk className="grid gap-2 p-3.5">
            <Bone className={`h-2.5 w-1/2 ${VAL}`} />
            <Bone className="h-1.5 w-4/5" />
            <span className={`mt-1 h-8 rounded-full ${INK}`} />
          </Blk>
          <Blk className="flex flex-col p-3.5">
            <span className="flex items-center gap-2"><span className="h-2 w-2 rounded-full bg-[var(--cb-up)]" /><Bone className="h-2 w-1/2" /></span>
            <div className="mt-3 grid flex-1 content-evenly gap-2.5">
              {[0, 1, 2].map((r) => (
                <span key={r} className="grid gap-1.5">
                  <Bone className="h-1.5 w-1/3" />
                  <span className="flex h-5 gap-[2px]">
                    {Array.from({ length: 24 }, (_, i) => (
                      <span key={i} className="flex-1 rounded-[2px]" style={{ background: (i * 7 + r * 5) % 23 === 4 ? "var(--cb-c5)" : "var(--cb-up)", opacity: 0.75 }} />
                    ))}
                  </span>
                </span>
              ))}
            </div>
          </Blk>
        </div>
      </div>
    </div>
  );
}

const WS_COLS: { dot: string; cards: number; tags: string[] }[] = [
  { dot: "var(--cb-faint)", cards: 3, tags: ["var(--cb-c2)", "var(--cb-c3)", "var(--cb-c5)"] },
  { dot: "var(--cb-primary)", cards: 2, tags: ["var(--cb-c1)", "var(--cb-c4)"] },
  { dot: "var(--cb-c5)", cards: 1, tags: ["var(--cb-c4)"] },
  { dot: "var(--cb-up)", cards: 2, tags: ["var(--cb-faint)", "var(--cb-c3)"] },
];

function WorkspaceSketch() {
  return (
    <div className="flex flex-1 flex-col gap-2.5">
      <div className="flex items-center gap-2">
        <SkPills n={2} first={92} w={76} />
      </div>
      <Blk className="flex flex-wrap items-center gap-x-4 gap-y-3 p-3.5">
        <span className="flex min-w-0 flex-[1_1_200px] items-start gap-2.5">
          <span className="mt-1 h-2.5 w-2.5 flex-none rounded-[3px] bg-[var(--cb-c1)]" />
          <span className="grid flex-1 gap-2"><Bone className={`h-2.5 w-4/5 ${VAL}`} /><Bone className="h-1.5 w-2/5" /></span>
        </span>
        <span className="flex items-center gap-3">
          <span className="hidden sm:flex">
            {[206, 162, 12, 181, 330].map((h) => <span key={h} className="cb-thumb -ml-1 h-6 w-6 rounded-full shadow-[0_0_0_2px_var(--cb-surface)] first:ml-0" style={hue(h)} />)}
          </span>
          <Ring v={25} />
          <span className={`h-8 w-24 rounded-full ${INK}`} />
        </span>
      </Blk>
      <div className="grid flex-1 grid-cols-2 gap-2.5 sm:grid-cols-4">
        {WS_COLS.map((col, ci) => (
          <div key={col.dot} className={`flex min-w-0 flex-col rounded-[16px] bg-[var(--cb-well)] p-1.5 ${ci > 1 ? "hidden sm:flex" : ""}`}>
            <span className="flex h-7 items-center gap-2 px-1.5">
              <span className="h-2 w-2 flex-none rounded-full" style={{ background: col.dot }} />
              <Bone className={`h-2 w-1/2 ${VAL}`} />
              <span className="ml-auto h-4 w-4 rounded-[5px] bg-[var(--cb-line)]" />
            </span>
            <div className="mt-1 grid flex-1 auto-rows-fr gap-1.5">
              {[0, 1, 2].map((r) =>
                r < col.cards ? (
                  <Blk key={r} className="flex flex-col justify-between gap-2 bg-[var(--cb-surface)] p-2.5">
                    <span className="flex items-center gap-1.5"><span className="h-1.5 w-1.5 rounded-full" style={{ background: col.tags[r] }} /><Bone className="h-1.5 w-1/4" /></span>
                    <span className="grid gap-1.5"><Bone className="h-2 w-11/12" /><Bone className="h-2 w-3/5" /></span>
                    <span className="h-1 overflow-hidden rounded-full bg-[var(--cb-line)]"><span className="block h-full rounded-full bg-[var(--cb-primary)]" style={{ width: `${[40, 65, 100][(ci + r) % 3]}%` }} /></span>
                    <span className="flex items-center gap-1.5"><span className="cb-thumb h-5 w-5 rounded-full" style={hue(HUES[(ci * 3 + r) % HUES.length] ?? 210)} /><Bone className="h-1.5 w-1/3" /></span>
                  </Blk>
                ) : (
                  <span key={r} className="rounded-[14px] border border-dashed border-[var(--cb-line-2)]" />
                ),
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

const SKETCH: Record<FullView, () => ReactNode> = {
  workspace: WorkspaceSketch,
  products: ProductsSketch,
  customers: CustomersSketch,
  feedback: FeedbackSketch,
  messages: MessagesSketch,
  email: EmailSketch,
  analytics: AnalyticsSketch,
  automations: AutomationsSketch,
  integrations: IntegrationsSketch,
  help: HelpSketch,
};

function LockedView({ id }: { id: FullView }) {
  const page = PAGES[id];
  const Icon = page.icon;
  const Sketch = SKETCH[id];
  return (
    <div className="cb-locked">
      <Land i={0} className="cb-pane flex flex-col p-3 sm:p-4" label={`${page.label} in the full template`}>
        <div className="cb-callout relative overflow-hidden rounded-[18px] p-5 sm:p-6">
          <div className="flex flex-wrap items-center gap-2.5">
            <span className="grid h-10 w-10 flex-none place-items-center rounded-[12px] bg-white/15">
              <Icon size={20} strokeWidth={1.9} aria-hidden="true" />
            </span>
            <span className="inline-flex items-center gap-1.5 rounded-full bg-white/15 px-3 py-1 text-[12.5px] font-semibold tracking-[0.01em]">
              <Lock size={14} strokeWidth={2.2} aria-hidden="true" />
              Included in the full Corbel template
            </span>
          </div>
          <h2 className="mt-4 text-[26px] font-semibold leading-[1.12] tracking-[-0.03em] sm:text-[30px]">What this page holds in the full template</h2>
          <p className="mt-2 text-[15px] leading-[1.45] text-white/80">{page.label} is one of the pages in the complete Corbel app. Here is what it does:</p>
        </div>
        <ul className="m-0 mt-5 grid list-none gap-3.5 px-1.5 pb-1.5">
          {FULL[id].map((pt, i) => (
            <motion.li key={pt} className="flex gap-3 text-[15.5px] font-medium leading-[1.5]" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5, ease: EXPO, delay: 0.2 + i * 0.06 }}>
              <span aria-hidden="true" className="mt-[8px] h-2.5 w-2.5 flex-none rounded-full bg-[var(--cb-primary)]" />
              {pt}
            </motion.li>
          ))}
        </ul>
      </Land>
      <motion.div
        aria-hidden="true"
        className="cb-pane flex min-h-[440px] min-w-0 flex-col overflow-hidden p-3 sm:p-4"
        initial={{ opacity: 0, y: 26, scale: 0.985 }}
        animate={{ opacity: 1, y: 0, scale: 1 }}
        transition={{ duration: 0.9, ease: EXPO, delay: 0.12 }}
      >
        <div className="cb-sk cb-well pointer-events-none flex flex-1 select-none flex-col rounded-[18px] p-2.5 sm:p-3">
          <Sketch />
        </div>
      </motion.div>
    </div>
  );
}

/* ── The top bar's More menu (lg+, under 1440px) ───────────────────────── */
function MoreMenu({ items, view, onGo, onClose, triggerRef }: { items: TabId[]; view: View; onGo: (v: View) => void; onClose: () => void; triggerRef: RefObject<HTMLElement | null> }) {
  const ref = useRef<HTMLDivElement>(null);
  const current = tabOf(view);
  useEffect(() => {
    ref.current?.querySelector<HTMLElement>("button")?.focus();
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") { onClose(); triggerRef.current?.focus(); } };
    const onDown = (e: PointerEvent) => {
      const t = e.target as Node;
      if (!ref.current?.contains(t) && !triggerRef.current?.contains(t)) onClose();
    };
    window.addEventListener("keydown", onKey);
    window.addEventListener("pointerdown", onDown);
    return () => { window.removeEventListener("keydown", onKey); window.removeEventListener("pointerdown", onDown); };
  }, [onClose, triggerRef]);
  return (
    <motion.div
      ref={ref}
      id="cb-more-menu"
      className="cb-float absolute right-0 top-[calc(100%+10px)] z-50 w-[248px] rounded-[20px] p-1.5"
      initial={{ opacity: 0, y: -6, scale: 0.97 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      exit={{ opacity: 0, y: -4, scale: 0.98, transition: { duration: 0.14 } }}
      transition={{ duration: 0.3, ease: BACK }}
      style={{ transformOrigin: "top right" }}
    >
      <ul className="m-0 grid list-none gap-0.5 p-0">
        {items.map((id) => {
          const p = PAGES[id];
          const on = current === id;
          return (
            <li key={id}>
              <button
                type="button"
                aria-current={on ? "page" : undefined}
                onClick={() => { onGo(id); onClose(); }}
                className={`flex h-11 w-full items-center gap-3 rounded-[14px] px-3 text-left text-[14px] font-semibold transition-colors ${on ? "bg-[var(--cb-pill)] text-[var(--cb-on-pill)]" : "hover:bg-[var(--cb-well)]"}`}
              >
                <p.icon size={18} aria-hidden="true" className={on ? "" : "cb-muted"} />
                {p.label}
                {p.full ? <><Lock size={13} strokeWidth={2.2} aria-hidden="true" className="ml-auto opacity-55" /><span className="sr-only">, full template page</span></> : null}
              </button>
            </li>
          );
        })}
      </ul>
    </motion.div>
  );
}

/* ── The phone's More sheet ────────────────────────────────────────────── */
function MoreSheet({ view, onGo, onClose, triggerRef }: { view: View; onGo: (v: View) => void; onClose: () => void; triggerRef: RefObject<HTMLButtonElement | null> }) {
  const ref = useRef<HTMLDivElement>(null);
  const close = useCallback(() => { onClose(); triggerRef.current?.focus(); }, [onClose, triggerRef]);
  useEffect(() => {
    (ref.current?.querySelector<HTMLElement>("[aria-current=page]") ?? ref.current?.querySelector<HTMLElement>("[data-sheet-item]"))?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") { e.preventDefault(); close(); return; }
      if (e.key !== "Tab" || !ref.current) return;
      const els = [...ref.current.querySelectorAll<HTMLElement>("button")];
      const first = els[0], last = els[els.length - 1];
      if (!first || !last) return;
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    };
    const mq = window.matchMedia("(min-width: 1024px)");
    const wide = () => { if (mq.matches) onClose(); };
    document.addEventListener("keydown", onKey);
    mq.addEventListener("change", wide);
    return () => { document.removeEventListener("keydown", onKey); mq.removeEventListener("change", wide); };
  }, [close, onClose]);
  return (
    <>
      <motion.button
        type="button"
        tabIndex={-1}
        aria-label="Close more pages"
        onClick={close}
        className="fixed inset-0 z-[44] cursor-default bg-[rgba(10,16,20,.32)] backdrop-blur-[2px] lg:hidden"
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        exit={{ opacity: 0 }}
      />
      <motion.div
        ref={ref}
        id="cb-more-sheet"
        role="dialog"
        aria-modal="true"
        aria-label="More pages"
        className="cb-float cb-scroll fixed inset-x-3 bottom-[calc(max(12px,env(safe-area-inset-bottom))+68px)] z-[45] mx-auto max-h-[calc(100dvh-110px)] max-w-[380px] overflow-y-auto rounded-[24px] p-2 text-[var(--cb-text)] lg:hidden"
        initial={{ opacity: 0, y: 16, scale: 0.97 }}
        animate={{ opacity: 1, y: 0, scale: 1 }}
        exit={{ opacity: 0, y: 10, scale: 0.98, transition: { duration: 0.16 } }}
        transition={{ duration: 0.35, ease: BACK }}
        style={{ transformOrigin: "bottom center" }}
      >
        <div className="flex items-center justify-between px-2.5 pb-0.5 pt-1">
          <p className="text-[15px] font-bold">More</p>
          <button type="button" onClick={close} aria-label="Close" className="cb-muted grid h-9 w-9 place-items-center rounded-full hover:bg-[var(--cb-well)] hover:text-[var(--cb-text)]">
            <X size={18} aria-hidden="true" />
          </button>
        </div>
        {PHONE_MORE.map((g) => (
          <nav key={g.id} aria-labelledby={`cb-more-${g.id}`} className="mt-0.5">
            <p id={`cb-more-${g.id}`} className="cb-faint px-3 pb-1 pt-2 text-[11px] font-semibold uppercase tracking-[0.06em]">{g.label}</p>
            <ul className="m-0 grid list-none gap-0.5 p-0">
              {g.items.map(({ id, sub }) => {
                const p = PAGES[id];
                const on = id === view;
                return (
                  <li key={id}>
                    <button
                      type="button"
                      data-sheet-item=""
                      aria-current={on ? "page" : undefined}
                      onClick={() => { onGo(id); close(); }}
                      className={`flex h-11 w-full items-center gap-3 rounded-[14px] pr-3 text-left text-[14.5px] font-semibold transition-colors ${sub ? "pl-9" : "pl-3"} ${on ? "bg-[var(--cb-pill)] text-[var(--cb-on-pill)]" : "hover:bg-[var(--cb-well)]"}`}
                    >
                      <p.icon size={sub ? 16 : 18} aria-hidden="true" className={on ? "" : "cb-muted"} />
                      {p.label}
                      {p.full ? <><Lock size={13} strokeWidth={2.2} aria-hidden="true" className="ml-auto opacity-55" /><span className="sr-only">, full template page</span></> : null}
                    </button>
                  </li>
                );
              })}
            </ul>
          </nav>
        ))}
      </motion.div>
    </>
  );
}

/* =========================================================================
   The shell
   ========================================================================= */

// Workbench adapter reuses the author's navigation and title components.
export { PillTabs, RiseTitle };

export default function CorbelDashboard({
  storeName: storeProp = "Corbel Supply Co.",
  ownerName: ownerProp = "Mara Reyes",
  palette: paletteProp = "mono",
  theme: themeProp = "light",
  className = "",
}: CorbelDashboardProps) {
  const reduce = useReducedMotion();
  const rootRef = useRef<HTMLDivElement>(null);
  const mainRef = useRef<HTMLElement>(null);
  const [theme, setTheme] = useState<CorbelTheme>(themeProp);
  useEffect(() => { setTheme(themeProp); }, [themeProp]);
  /* props set the starting look and names; Settings owns them afterwards */
  const [palette, setPalette] = useState<CorbelPalette>(paletteProp);
  useEffect(() => { setPalette(paletteProp); }, [paletteProp]);
  const [ownerName, setOwnerName] = useState(ownerProp);
  useEffect(() => { setOwnerName(ownerProp); }, [ownerProp]);
  const [storeName, setStoreName] = useState(storeProp);
  useEffect(() => { setStoreName(storeProp); }, [storeProp]);
  const [view, setView] = useState<View>("dashboard");
  const [orders, setOrders] = useState<Order[]>(SEED_ORDERS);
  const [openOrder, setOpenOrder] = useState<string | null>(null);
  const [bell, setBell] = useState(false);
  const [unread, setUnread] = useState<Set<string>>(() => new Set(["n1", "n2", "n3"]));
  const [toasts, setToasts] = useState<{ id: number; text: string }[]>([]);
  const [live, setLive] = useState(1284);
  const [moreMenu, setMoreMenu] = useState(false);
  const [moreSheet, setMoreSheet] = useState(false);
  const tabsWrap = useRef<HTMLDivElement>(null);
  const moreTabRef = useRef<HTMLElement | null>(null);
  const sheetBtnRef = useRef<HTMLButtonElement | null>(null);
  const wideTabs = useMedia("(min-width: 1440px)");
  const closeMenu = useCallback(() => setMoreMenu(false), []);
  const closeSheet = useCallback(() => setMoreSheet(false), []);
  useEffect(() => { if (wideTabs) setMoreMenu(false); }, [wideTabs]);

  const team: Member[] = useMemo(() => [
    { initials: initialsOf(ownerName) || "MR", name: ownerName, hue: 206 },
    { initials: "JO", name: "Jonah Okafor", hue: 162 },
    { initials: "AP", name: "Ana Petrova", hue: 12 },
    { initials: "LT", name: "Leo Tanaka", hue: 181 },
    { initials: "PS", name: "Priya Shah", hue: 330 },
  ], [ownerName]);

  /* live shoppers drift a little every few seconds */
  useEffect(() => {
    let seed = 172;
    const rand = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
    const t = window.setInterval(() => setLive((n) => Math.max(1110, Math.min(1490, n + Math.round((rand() - 0.46) * 42)))), 2600);
    return () => window.clearInterval(t);
  }, []);

  const toast = useCallback((text: string) => {
    const id = Date.now() + Math.random();
    setToasts((t) => [...t.slice(-2), { id, text }]);
    window.setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 2800);
  }, []);

  const go = useCallback((v: View) => {
    setView(v);
    setBell(false);
    setMoreMenu(false);
    mainRef.current?.scrollTo({ top: 0 });
    if (typeof window !== "undefined" && window.matchMedia("(max-width: 1023.98px)").matches) {
      const top = rootRef.current?.getBoundingClientRect().top ?? 0;
      if (top < 0) window.scrollBy({ top, behavior: reduce ? "auto" : "smooth" });
    }
  }, [reduce]);

  const toggleTheme = (btn: HTMLElement | null) => setThemeTo(theme === "dark" ? "light" : "dark", btn);
  const setThemeTo = (next: CorbelTheme, btn?: HTMLElement | null) => {
    if (next === theme) return;
    const flip = () => { if (rootRef.current) rootRef.current.dataset.theme = next; setTheme(next); };
    const doc = document as Document & { startViewTransition?: (cb: () => void) => { ready: Promise<void> } };
    if (!doc.startViewTransition || reduce || !btn) { flip(); return; }
    const r = btn.getBoundingClientRect();
    const x = r.left + r.width / 2, y = r.top + r.height / 2;
    const end = Math.hypot(Math.max(x, window.innerWidth - x), Math.max(y, window.innerHeight - y));
    doc.startViewTransition(flip).ready.then(() => {
      document.documentElement.animate(
        { clipPath: [`circle(0px at ${x}px ${y}px)`, `circle(${end}px at ${x}px ${y}px)`] },
        { duration: 620, easing: "cubic-bezier(.65,0,.35,1)", pseudoElement: "::view-transition-new(root)" },
      );
    }).catch(() => { /* the wipe is decoration */ });
  };

  const advance = (id: string) => {
    let label = "";
    setOrders((os) => os.map((o) => {
      if (o.id !== id) return o;
      const next = FLOW[FLOW.indexOf(o.status) + 1];
      if (!next) return o;
      label = STATUS_LABEL[next].toLowerCase();
      return { ...o, status: next, history: [...o.history, { status: next, ago: 0, by: ownerName }] };
    }));
    window.setTimeout(() => { if (label) toast(`Order ${id} marked as ${label}`); }, 0);
  };

  /* close the bell on Esc or an outside click */
  useEffect(() => {
    if (!bell) return;
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") setBell(false); };
    const onDown = (e: PointerEvent) => { if (!(e.target as HTMLElement).closest("[data-cb-bell]")) setBell(false); };
    window.addEventListener("keydown", onKey);
    window.addEventListener("pointerdown", onDown);
    return () => { window.removeEventListener("keydown", onKey); window.removeEventListener("pointerdown", onDown); };
  }, [bell]);

  const openOrders = orders.filter(isOpen).length;
  const me = team[0];
  const unreadN = unread.size;

  /* the top tabs: all seven from 1440px, the first four and More below that */
  const curTab = tabOf(view);
  const shownTabs = wideTabs ? TABS : TABS.slice(0, TABS_NARROW);
  const overTabs = wideTabs ? [] : TABS.slice(TABS_NARROW);
  const curInMore = curTab !== null && overTabs.includes(curTab);
  const tabValue: TabId | "more" | null = curInMore ? "more" : curTab;
  const tabItems: PillItem<TabId | "more">[] = [
    ...shownTabs.map((id) => ({ id, label: PAGES[id].label, locked: PAGES[id].full, count: id === "orders" ? openOrders : undefined })),
    ...(overTabs.length
      ? [{
          id: "more" as const,
          label: "More",
          current: false,
          trail: <ChevronDown size={14} strokeWidth={2.4} aria-hidden="true" className={`-ml-0.5 transition-transform ${moreMenu ? "rotate-180" : ""}`} />,
          sr: curInMore && curTab ? `, showing ${PAGES[curTab].label}` : undefined,
          attrs: { "aria-expanded": moreMenu, "aria-controls": moreMenu ? "cb-more-menu" : undefined },
        }]
      : []),
  ];
  const subs = curTab ? SUBS[curTab] : undefined;
  const locked = isFull(view);

  /* phones: the pages that are not on the dock live behind More */
  const inSheet = isFull(view) || view === "settings";
  const dockBtns: { id: string; label: string; icon: LucideIcon; onClick: (el: HTMLButtonElement) => void; current?: boolean; expanded?: boolean; count?: number; bell?: boolean; locked?: boolean; className?: string }[] = [
    { id: "workspace", label: "Workspace", icon: Kanban, onClick: () => go("workspace"), current: view === "workspace", locked: true, className: "max-lg:hidden" },
    { id: "settings", label: "Settings", icon: Settings, onClick: () => go("settings"), current: view === "settings", className: "max-lg:hidden" },
    { id: "help", label: "Help center", icon: CircleHelp, onClick: () => go("help"), current: view === "help", locked: true, className: "max-lg:hidden" },
    { id: "more", label: "More pages", icon: MoreHorizontal, onClick: () => { setBell(false); setMoreSheet((o) => !o); }, expanded: moreSheet, className: "lg:hidden" },
    { id: "bell", label: "Notifications", icon: Bell, onClick: () => setBell((b) => !b), expanded: bell, bell: true },
    { id: "theme", label: theme === "dark" ? "Switch to light theme" : "Switch to dark theme", icon: theme === "dark" ? Sun : Moon, onClick: (el) => toggleTheme(el) },
  ];

  return (
    <MotionConfig reducedMotion="user">
      <div
        ref={rootRef}
        data-theme={theme}
        data-palette={palette}
        className={`cb relative isolate w-full min-w-0 overflow-x-clip lg:h-[100dvh] lg:overflow-hidden ${className}`}
      >
        <style>{STYLE}</style>
        <div className="cb-mesh pointer-events-none fixed inset-0 -z-10 overflow-hidden lg:absolute" aria-hidden="true"><i /><i /><i /></div>

        <div className="relative mx-auto flex w-full max-w-[100rem] flex-col lg:h-full">
          {/* the dock: a dark pill at the left edge (lg+), a bar at the bottom below */}
          <div className="fixed inset-x-0 bottom-[max(12px,env(safe-area-inset-bottom))] z-40 flex justify-center lg:absolute lg:inset-x-auto lg:bottom-0 lg:left-5 lg:top-0 lg:items-center">
            <motion.nav
              aria-label="Workspace and tools"
              data-cb-bell=""
              className="relative flex gap-1 rounded-full bg-[var(--cb-dock)] p-1.5 text-[var(--cb-on-dock)] shadow-[0_20px_40px_-18px_rgba(10,20,30,.5)] lg:flex-col lg:p-2 [.cb[data-theme=dark]_&]:shadow-[inset_0_0_0_1px_var(--cb-line),0_20px_40px_-18px_rgba(0,0,0,.6)] [.cb[data-theme=dark]_&]:backdrop-blur-[18px]"
              initial={{ opacity: 0, scale: 0.9 }}
              animate={{ opacity: 1, scale: 1 }}
              transition={{ duration: 0.7, ease: EXPO, delay: 0.1 }}
            >
              <button type="button" onClick={() => go("dashboard")} aria-current={view === "dashboard" ? "page" : undefined} aria-label="Dashboard" className="cb-dock-btn lg:hidden"><Logo className="h-[18px] w-[18px]" /></button>
              <button type="button" onClick={() => go("orders")} aria-current={view === "orders" ? "page" : undefined} aria-label={`Orders, ${openOrders} open`} className="cb-dock-btn lg:hidden">
                <ShoppingCart size={18} aria-hidden="true" />
                <span className="absolute right-px top-0.5 h-[18px] min-w-[18px] rounded-full bg-[var(--cb-coral)] px-[5px] text-center text-[11px] font-bold leading-[18px] text-[#14202a]">{openOrders}</span>
              </button>
              <span className="mx-1 my-2.5 w-px bg-white/15 lg:hidden" aria-hidden="true" />
              {dockBtns.map((b, i) => (
                <div key={b.id} className="contents">
                  {b.id === "bell" && <span className="mx-1 my-2.5 w-px bg-white/15 lg:mx-2.5 lg:my-1 lg:h-px lg:w-auto" aria-hidden="true" />}
                  <button
                    type="button"
                    ref={b.id === "more" ? sheetBtnRef : undefined}
                    onClick={(e) => b.onClick(e.currentTarget)}
                    aria-label={b.count ? `${b.label}, ${b.count} open cards` : b.locked ? `${b.label}, full template page` : b.id === "more" && inSheet ? `${b.label}, showing ${PAGES[view].label}` : b.label}
                    aria-current={b.current ? "page" : undefined}
                    aria-expanded={b.bell || b.id === "more" ? b.expanded : undefined}
                    aria-haspopup={b.bell || b.id === "more" ? "dialog" : undefined}
                    aria-controls={b.id === "more" && b.expanded ? "cb-more-sheet" : undefined}
                    data-on={b.id === "more" && inSheet ? "true" : undefined}
                    className={`cb-dock-btn ${b.className ?? ""}`}
                  >
                    <motion.span key={b.id === "theme" ? theme : b.id} className="inline-flex" initial={b.id === "theme" ? { opacity: 0, scale: 0.8 } : false} animate={{ opacity: 1, scale: 1 }} transition={{ duration: 0.45, ease: BACK }}>
                      <b.icon size={18} aria-hidden="true" />
                    </motion.span>
                    {b.count ? <span className="absolute right-px top-0.5 h-[18px] min-w-[18px] rounded-full bg-[var(--cb-coral)] px-[5px] text-center text-[11px] font-bold leading-[18px] text-[#14202a]">{b.count}</span> : null}
                    {b.bell && unreadN > 0 && <span className="absolute right-[11px] top-[10px] h-2 w-2 rounded-full bg-[var(--cb-down)] shadow-[0_0_0_2px_var(--cb-dock)]" aria-hidden="true" />}
                    {b.locked && <Lock size={9} strokeWidth={2.6} aria-hidden="true" className="absolute bottom-[8px] right-[8px] opacity-60" />}
                    <span className="cb-tipr">{b.id === "theme" ? "Theme" : b.label}</span>
                  </button>
                </div>
              ))}

              {/* notifications */}
              <AnimatePresence>
                {bell && (
                  <div className="absolute bottom-[calc(100%+10px)] left-1/2 w-[min(360px,calc(100vw-24px))] -translate-x-1/2 lg:bottom-auto lg:left-[calc(100%+14px)] lg:top-1/2 lg:translate-x-0 lg:-translate-y-1/2">
                    <motion.div
                      role="dialog"
                      aria-label="Notifications"
                      className="cb-float overflow-hidden rounded-[22px] text-[var(--cb-text)]"
                      initial={{ opacity: 0, scale: 0.95, y: 8 }}
                      animate={{ opacity: 1, scale: 1, y: 0 }}
                      exit={{ opacity: 0, scale: 0.97, y: 4, transition: { duration: 0.15 } }}
                      transition={{ duration: 0.35, ease: BACK }}
                    >
                      <div className="flex items-center justify-between border-b border-[var(--cb-line)] px-4 py-3.5">
                        <b className="text-sm font-bold">Notifications</b>
                        <button type="button" className="text-[12.5px] font-semibold text-[var(--cb-primary-ink)] hover:underline" onClick={() => setUnread(new Set())}>Mark all read</button>
                      </div>
                      <ul className="m-0 list-none p-0">
                        {NOTICES.map((n, i) => {
                          const on = unread.has(n.id);
                          return (
                            <motion.li key={n.id} className={`flex gap-[11px] border-b border-[var(--cb-line)] px-4 py-3 transition-colors last:border-b-0 ${on ? "bg-[color-mix(in_srgb,var(--cb-primary-soft)_55%,transparent)]" : ""}`} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.05 + i * 0.04, duration: 0.4 }}>
                              <span className="cb-well grid h-8 w-8 flex-none place-items-center rounded-full text-[var(--cb-primary)]"><n.icon size={16} aria-hidden="true" /></span>
                              <span className="min-w-0"><p className="text-[13.5px]">{n.text}</p><small className="cb-faint text-xs">{relTime(n.ago)}{on ? " · new" : ""}</small></span>
                            </motion.li>
                          );
                        })}
                      </ul>
                    </motion.div>
                  </div>
                )}
              </AnimatePresence>
            </motion.nav>
          </div>

          {/* top bar */}
          <motion.header
            className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-3.5 px-4 pb-3 pt-4 sm:px-6 lg:grid-cols-[auto_1fr_auto] lg:gap-5 lg:pb-5 lg:pl-[104px] lg:pr-7 lg:pt-[22px]"
            initial={{ opacity: 0, y: -10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.7, ease: EXPO }}
          >
            <button type="button" onClick={() => go("dashboard")} className="inline-flex min-w-0 items-center gap-2.5 rounded-[14px] text-left" aria-label={`${storeName}: dashboard`}>
              <span className="grid h-10 w-10 flex-none place-items-center rounded-[13px] bg-[var(--cb-pill)] text-[var(--cb-on-pill)]"><Logo className="h-5 w-5" /></span>
              <span className="grid min-w-0 leading-[1.2]">
                <b className="truncate text-[17px] font-bold tracking-[-0.02em] max-md:text-[15px]">{storeName}</b>
                <small className="cb-muted whitespace-nowrap text-xs max-xl:hidden">Online and two shops</small>
              </span>
            </button>
            <div ref={tabsWrap} className="relative hidden min-w-0 justify-self-center lg:block">
              <PillTabs<TabId | "more">
                variant="ink"
                label="Primary"
                value={tabValue}
                onSelect={(v) => {
                  if (v !== "more") { go(v); return; }
                  moreTabRef.current = tabsWrap.current?.querySelector<HTMLElement>('[data-tab="more"]') ?? null;
                  setMoreMenu((o) => !o);
                }}
                items={tabItems}
              />
              <AnimatePresence>
                {moreMenu && overTabs.length > 0 && <MoreMenu items={overTabs} view={view} onGo={go} onClose={closeMenu} triggerRef={moreTabRef} />}
              </AnimatePresence>
            </div>
            <div className="flex items-center gap-2.5 justify-self-end">
              <div className="flex px-1 max-xl:hidden" aria-label="Team online: 4 people" role="img">
                {team.slice(0, 3).map((m, i) => <span key={m.initials} className="relative -ml-1.5 first:ml-0" style={{ zIndex: 4 - i }}><Avatar m={m} size={28} ring /></span>)}
                <span className="relative -ml-1.5 grid h-7 w-7 place-items-center rounded-full bg-[var(--cb-glass-3)] text-[11px] font-bold shadow-[0_0_0_2px_var(--cb-bg)] cb-muted">+2</span>
              </div>
              {me && <span className="grid h-11 w-11 place-items-center rounded-full bg-[var(--cb-glass-2)] p-0.5 shadow-[inset_0_0_0_1px_var(--cb-rim)]" title={me.name}><Avatar m={me} size={38} /><span className="sr-only">Signed in as {me.name}</span></span>}
            </div>
          </motion.header>

          <main ref={mainRef} className={`cb-scroll min-w-0 flex-1 px-4 pb-[120px] sm:px-6 lg:overflow-y-auto lg:pb-10 lg:pl-[104px] lg:pr-7 ${locked ? "lg:flex lg:flex-col" : ""}`}>
            {/* page head: the title, the glass row of sub-pages, live shoppers */}
            <div className="mb-5 flex min-h-12 flex-wrap items-center gap-x-[clamp(20px,2.4vw,36px)] gap-y-3 max-md:mb-4">
              <RiseTitle key={view} text={TITLES[view]} />
              {subs && (
                <motion.div key={`sub-${curTab}`} className="min-w-0 max-w-full max-md:order-3" initial={{ opacity: 0, x: -12 }} animate={{ opacity: 1, x: 0 }} transition={{ duration: 0.5, ease: EXPO }}>
                  <PillTabs<View>
                    variant="glass"
                    label="In this section"
                    value={view}
                    onSelect={go}
                    items={subs.map((x) => ({ id: x.id, label: x.label, locked: PAGES[x.id].full }))}
                  />
                </motion.div>
              )}
              <div className="ml-auto inline-flex h-[34px] items-center gap-[7px] rounded-full bg-[var(--cb-mint)] pl-3 pr-[13px] text-[13.5px] font-semibold text-[#14202a] [.cb[data-palette=mono][data-theme=dark]_&]:bg-[var(--cb-glass-2)] [.cb[data-palette=mono][data-theme=dark]_&]:text-[var(--cb-text)] [.cb[data-palette=mono]:not([data-theme=dark])_&]:shadow-[inset_0_0_0_1px_var(--cb-line)]" title="Shoppers on the website and in the two stores right now">
                <span className="cb-ping relative h-[7px] w-[7px] rounded-full bg-current" aria-hidden="true" />
                <Odometer value={live} />
                <span className="sr-only">{num(live)} shoppers live now</span>
                <span className="font-medium max-md:hidden">live now</span>
              </div>
            </div>

            <AnimatePresence mode="wait" initial={false}>
              <motion.div key={view} className={locked ? "flex flex-col lg:flex-1" : undefined} exit={{ opacity: 0, y: -8, transition: { duration: 0.2 } }}>
                {view === "dashboard" && <DashboardView storeName={storeName} onGo={go} toast={toast} />}
                {view === "orders" && <OrdersView orders={orders} onOpen={setOpenOrder} />}
                {view === "settings" && (
                  <SettingsView
                    theme={theme}
                    palette={palette}
                    onTheme={setThemeTo}
                    onPalette={setPalette}
                    owner={ownerName}
                    store={storeName}
                    onSave={({ name, store }) => { setOwnerName(name); setStoreName(store); }}
                    toast={toast}
                    team={team}
                  />
                )}
                {isFull(view) && <LockedView id={view} />}
              </motion.div>
            </AnimatePresence>
          </main>
        </div>

        <AnimatePresence>
          {moreSheet && <MoreSheet view={view} onGo={go} onClose={closeSheet} triggerRef={sheetBtnRef} />}
        </AnimatePresence>

        <OrderSheet order={orders.find((o) => o.id === openOrder) ?? null} onClose={() => setOpenOrder(null)} onAdvance={advance} />

        {/* toasts */}
        <div className="pointer-events-none fixed inset-x-3 bottom-[92px] z-[90] grid justify-items-center gap-2 lg:bottom-[18px]" role="status" aria-live="polite">
          <AnimatePresence>
            {toasts.map((t) => (
              <motion.div
                key={t.id}
                layout
                className="pointer-events-auto flex max-w-[min(400px,calc(100vw-36px))] items-center gap-2.5 rounded-full bg-[var(--cb-pill)] py-2.5 pl-2.5 pr-4 text-[13.5px] font-semibold text-[var(--cb-on-pill)] shadow-[var(--cb-shadow-pop)]"
                initial={{ opacity: 0, y: 16, scale: 0.96 }}
                animate={{ opacity: 1, y: 0, scale: 1 }}
                exit={{ opacity: 0, y: 8, scale: 0.98, transition: { duration: 0.2 } }}
                transition={{ duration: 0.45, ease: BACK }}
              >
                <span className="grid h-[26px] w-[26px] flex-none place-items-center rounded-full bg-[var(--cb-mint)] text-[#14202a] shadow-[inset_0_0_0_1px_rgba(0,0,0,.08)]"><Check size={14} strokeWidth={2.4} aria-hidden="true" /></span>
                {t.text}
              </motion.div>
            ))}
          </AnimatePresence>
        </div>
      </div>
    </MotionConfig>
  );
}
