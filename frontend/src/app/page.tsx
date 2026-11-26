"use client";

import { useState, useEffect, useRef } from "react";
import ReportModal from "@/components/ReportModal";
import Image from "next/image";
import BackgroundEffects from "@/components/BackgroundEffects";
import ReportOverview, { Delta, money } from "@/components/home/ReportOverview";
import { StatsStrip, SectionTabs, Explorer, Recent, Investigating, Failed } from "@/components/home/Home";
import FadeImg from "@/components/home/FadeImg";
import AmbientLight from "@/components/AmbientLight";
import BottomIsland, { Icons, SectionsSheet } from "@/components/BottomIsland";
import AskPanel from "@/components/home/AskPanel";
import { CountUp } from "@/components/home/Motion";
import Link from "next/link";
import MarketContextTab, { EcosystemList } from "@/components/v3/MarketContextTab";
import { ProductSwitch, SectionHead, SiteFooter, Stat, fmtPct, fmtUsd } from "@/components/v3/ui";
import LiquidityTab from "@/components/v3/LiquidityTab";
import FailureGraphTab from "@/components/v3/FailureGraphTab";
import MonitorPanel, { addToWatchlist, useOwnerId } from "@/components/v3/MonitorPanel";
import MethodologyPanel from "@/components/v3/MethodologyPanel";

const EXPLORER_PROJECTS = [
  { symbol: "SCR", name: "Scroll", score: 82, reason: "TVL EXHAUSTION", velocity: "Accelerating", halfLife: "45 days", sustainability: "0.22", trend: [-15, -30, -55, -70, -82], icon: "https://s2.coinmarketcap.com/static/img/coins/64x64/26998.png", drawdown: "-68.5%", summary: "Severe post-airdrop TVL flight and capital exhaustion. Real DEX liquidity down to critical levels despite zkEVM tech." },
  { symbol: "ROUTE", name: "Router Protocol", score: 63, reason: "ECONOMIC FAILURE", velocity: "Accelerating", halfLife: "15 days", sustainability: "0.20", trend: [-10, -20, -50, -65, -80], icon: "https://s2.coinmarketcap.com/static/img/coins/64x64/32544.png", drawdown: "-87.3%", summary: "Revenue fails to cover infrastructure costs, causing a liquidity spiral and heavy reliance on inflationary emissions." },
  { symbol: "SAFEMOON", name: "SafeMoon", score: 99, reason: "LIQUIDITY SPIRAL", velocity: "Terminal", halfLife: "0 days", sustainability: "0.00", trend: [-50, -70, -90, -99, -99], icon: "https://s2.coinmarketcap.com/static/img/coins/64x64/8757.png", drawdown: "-99.9%", summary: "Complete depletion of liquidity pool. Toxic tokenomics led to an irreversible death spiral and zero market confidence." },
  { symbol: "FTT", name: "FTX Token", score: 100, reason: "HOLDER EXODUS", velocity: "Terminal", halfLife: "Dead", sustainability: "0.00", trend: [-80, -95, -99, -100, -100], icon: "https://s2.coinmarketcap.com/static/img/coins/64x64/4195.png", drawdown: "-99.5%", summary: "Catastrophic loss of utility and backing. Collapsed due to centralized fraud and immediate holder capitulation." },
  { symbol: "LUNA", name: "Terra", score: 100, reason: "MARKET COLLAPSE", velocity: "Terminal", halfLife: "Dead", sustainability: "0.00", trend: [-40, -90, -100, -100, -100], icon: "https://s2.coinmarketcap.com/static/img/coins/64x64/4172.png", drawdown: "-99.9%", summary: "Algorithmic depeg caused hyper-inflationary minting, wiping out $40B in market cap within a matter of days." },
  { symbol: "CEL", name: "Celsius", score: 100, reason: "BANKRUPT", velocity: "Terminal", halfLife: "Dead", sustainability: "0.00", trend: [-90, -95, -99, -100, -100], icon: "https://s2.coinmarketcap.com/static/img/coins/64x64/2700.png", drawdown: "-99.8%", summary: "Platform insolvency and massive fraud. Token frozen with zero underlying utility or economic future." },
  { symbol: "VGX", name: "Voyager", score: 100, reason: "BANKRUPT", velocity: "Terminal", halfLife: "Dead", sustainability: "0.00", trend: [-85, -90, -95, -99, -100], icon: "https://s2.coinmarketcap.com/static/img/coins/64x64/1817.png", drawdown: "-99.5%", summary: "Centralized lending collapse. Total loss of customer funds eradicated any fundamental value in the platform token." },
  { symbol: "USTC", name: "TerraClassicUSD", score: 100, reason: "DEPEGGED", velocity: "Terminal", halfLife: "Dead", sustainability: "0.00", trend: [-95, -98, -99, -99, -99], icon: "https://s2.coinmarketcap.com/static/img/coins/64x64/7129.png", drawdown: "-97.5%", summary: "Permanent algorithmic depeg. Confidence destroyed with no mathematical path to repegging to $1." },
  { symbol: "EOS", name: "EOS", score: 85, reason: "ABANDONED", velocity: "Terminal", halfLife: "30 days", sustainability: "0.10", trend: [-30, -50, -60, -70, -80], icon: "https://s2.coinmarketcap.com/static/img/coins/64x64/1765.png", drawdown: "-96.5%", summary: "Initial $4B ICO capital dissipated. Completely abandoned by core founders and failing to attract any new developer ecosystem." },
  { symbol: "NEO", name: "NEO", score: 90, reason: "GHOST CHAIN", velocity: "Terminal", halfLife: "45 days", sustainability: "0.15", trend: [-40, -50, -65, -75, -85], icon: "https://s2.coinmarketcap.com/static/img/coins/64x64/1376.png", drawdown: "-92.5%", summary: "Zero active developer ecosystem or meaningful dApps. Retail volume completely dried up, leaving only historical bagholders." },
  { symbol: "ALGO", name: "Algorand", score: 75, reason: "ECONOMIC FAILURE", velocity: "Accelerating", halfLife: "120 days", sustainability: "0.25", trend: [-20, -30, -45, -55, -60], icon: "https://s2.coinmarketcap.com/static/img/coins/64x64/4030.png", drawdown: "-95.8%", summary: "Severe token inflation outpaced network demand. Excellent technology unable to find product-market fit or user velocity." },
  { symbol: "LTC", name: "Litecoin", score: 68, reason: "OBSOLESCENCE", velocity: "Accelerating", halfLife: "180 days", sustainability: "0.50", trend: [-20, -25, -30, -35, -40], icon: "https://s2.coinmarketcap.com/static/img/coins/64x64/2.png", drawdown: "-78.4%", summary: "Legacy payments network losing mindshare to L2s and stablecoins. Transaction fee revenue too low to sustain future security." },
  { symbol: "CRV", name: "Curve DAO", score: 65, reason: "LIQUIDATION RISK", velocity: "Accelerating", halfLife: "90 days", sustainability: "0.60", trend: [-15, -30, -45, -50, -55], icon: "https://s2.coinmarketcap.com/static/img/coins/64x64/6538.png", drawdown: "-94.2%", summary: "Founder over-leverage created systemic liquidation spirals. Revenue is strong but structural tokenomics are highly dilutive." },
  { symbol: "DOT", name: "Polkadot", score: 60, reason: "DEVELOPER BLEED", velocity: "Accelerating", halfLife: "200 days", sustainability: "0.35", trend: [-5, -15, -30, -40, -45], icon: "https://s2.coinmarketcap.com/static/img/coins/64x64/6636.png", drawdown: "-88.1%", summary: "Complex architecture leading to developer exodus. Treasury spending vastly outpaces network revenue generation." },
  { symbol: "ADA", name: "Cardano", score: 55, reason: "STAGNANT", velocity: "Accelerating", halfLife: "365 days", sustainability: "0.45", trend: [-10, -15, -20, -25, -30], icon: "https://s2.coinmarketcap.com/static/img/coins/64x64/2010.png", drawdown: "-85.2%", summary: "Severe lack of on-chain utility and user velocity. High market cap supported entirely by speculative holder conviction." },
  { symbol: "COMP", name: "Compound", score: 55, reason: "STAGNANT", velocity: "Accelerating", halfLife: "300 days", sustainability: "0.55", trend: [-5, -15, -25, -20, -30], icon: "https://s2.coinmarketcap.com/static/img/coins/64x64/5692.png", drawdown: "-93.5%", summary: "Losing lending market share to competitors. Governance token utility remains weak compared to actual protocol TVL." },
  { symbol: "SNX", name: "Synthetix", score: 50, reason: "UNDER STRESS", velocity: "Decelerating", halfLife: "250 days", sustainability: "0.70", trend: [-10, -15, -20, -15, -10], icon: "https://s2.coinmarketcap.com/static/img/coins/64x64/2586.png", drawdown: "-89.4%", summary: "High inflationary rewards required to maintain system debt. Struggling to migrate to a truly sustainable real-yield model." },
  { symbol: "WLD", name: "Worldcoin", score: 45, reason: "UNDER STRESS", velocity: "Accelerating", halfLife: "120 days", sustainability: "0.85", trend: [-5, -15, -25, -20, -35], icon: "https://s2.coinmarketcap.com/static/img/coins/64x64/26997.png", drawdown: "-72.1%", summary: "Aggressive VC unlock schedule applying constant sell pressure despite high foundational backing and global rollout." },
  { symbol: "XRP", name: "XRP", score: 45, reason: "UNDER STRESS", velocity: "Decelerating", halfLife: "Infinite", sustainability: "0.60", trend: [-5, 5, -10, -5, 2], icon: "https://s2.coinmarketcap.com/static/img/coins/64x64/52.png", drawdown: "-82.4%", summary: "Ongoing regulatory overhang suppresses institutional adoption. Massive supply held in escrow continues to dilute retail float." },
  { symbol: "UNI", name: "Uniswap", score: 35, reason: "HEALTHY", velocity: "Decelerating", halfLife: "Infinite", sustainability: "0.90", trend: [10, -5, -10, 15, 30], icon: "https://s2.coinmarketcap.com/static/img/coins/64x64/7083.png", drawdown: "-75.6%", summary: "Massive market share in DEX volume. Regulatory threats are the primary risk, while protocol economics remain highly robust." },
  { symbol: "SHIB", name: "Shiba Inu", score: 30, reason: "HEALTHY", velocity: "Decelerating", halfLife: "Infinite", sustainability: "UNKNOWN", trend: [2, 5, 10, -5, 8], icon: "https://s2.coinmarketcap.com/static/img/coins/64x64/5994.png", drawdown: "-79.2%", summary: "Extremely strong retail community. Surprisingly resilient liquidity profile despite lack of fundamental economic infrastructure." },
  { symbol: "AVAX", name: "Avalanche", score: 25, reason: "HEALTHY", velocity: "Stable", halfLife: "Infinite", sustainability: "0.78", trend: [5, -2, 8, 12, 10], icon: "https://s2.coinmarketcap.com/static/img/coins/64x64/5805.png", drawdown: "-78.1%", summary: "Solid sub-net architecture adoption. High token inflation is being slowly offset by strong transactional burn mechanisms." },
  { symbol: "AAVE", name: "Aave", score: 25, reason: "HEALTHY", velocity: "Stable", halfLife: "Infinite", sustainability: "0.88", trend: [10, 15, 10, 20, 25], icon: "https://s2.coinmarketcap.com/static/img/coins/64x64/7278.png", drawdown: "-72.4%", summary: "Dominant lending market protocol. Revenue cleanly covers safety module incentives, creating a highly sustainable flywheel." },
  { symbol: "MKR", name: "Maker", score: 22, reason: "HEALTHY", velocity: "Stable", halfLife: "Infinite", sustainability: "0.95", trend: [15, 20, 25, 15, 30], icon: "https://s2.coinmarketcap.com/static/img/coins/64x64/1518.png", drawdown: "-45.3%", summary: "RWA integration generating massive real-world yield. Buyback and burn mechanisms creating mathematically sound deflation." },
  { symbol: "DOGE", name: "Dogecoin", score: 20, reason: "HEALTHY", velocity: "Stable", halfLife: "Infinite", sustainability: "UNKNOWN", trend: [5, 2, -5, 10, 15], icon: "https://s2.coinmarketcap.com/static/img/coins/64x64/74.png", drawdown: "-75.8%", summary: "Original memetic asset with L1 security. Constant inflation is easily absorbed by massive, cult-like global liquidity." },
  { symbol: "BNB", name: "BNB", score: 18, reason: "HEALTHY", velocity: "Stable", halfLife: "Infinite", sustainability: "0.80", trend: [1, 2, 0, -2, 5], icon: "https://s2.coinmarketcap.com/static/img/coins/64x64/1839.png", drawdown: "-18.5%", summary: "Sustained by massive exchange revenue and active burn mechanism. High centralization risk but perfect economic sustainability." },
  { symbol: "PEPE", name: "Pepe", score: 15, reason: "HEALTHY", velocity: "Decelerating", halfLife: "Healthy", sustainability: "UNKNOWN", trend: [10, 5, -5, -2, 10], icon: "https://s2.coinmarketcap.com/static/img/coins/64x64/24478.png", drawdown: "-45.2%", summary: "Pure memetic asset with zero infrastructure cost. Sustained by high trading volume and strong community retention." },
  { symbol: "LINK", name: "Chainlink", score: 15, reason: "HEALTHY", velocity: "Stable", halfLife: "Infinite", sustainability: "0.85", trend: [0, -5, 10, 15, 20], icon: "https://s2.coinmarketcap.com/static/img/coins/64x64/1975.png", drawdown: "-65.0%", summary: "Monopoly on oracle services with heavy institutional adoption. Tokenomics upgrading to capture real protocol revenue." },
  { symbol: "SOL", name: "Solana", score: 12, reason: "HEALTHY", velocity: "Stable", halfLife: "Infinite", sustainability: "0.75", trend: [15, 25, 30, 20, 45], icon: "https://s2.coinmarketcap.com/static/img/coins/64x64/5426.png", drawdown: "-35.0%", summary: "High throughput ecosystem with extreme user activity. Strong liquidity inflows offset relatively high validator inflation." },
  { symbol: "ETH", name: "Ethereum", score: 8, reason: "HEALTHY", velocity: "Stable", halfLife: "Infinite", sustainability: "0.92", trend: [2, 5, 8, 10, 12], icon: "https://s2.coinmarketcap.com/static/img/coins/64x64/1027.png", drawdown: "-22.1%", summary: "Dominant smart contract platform. Fee revenue heavily outweighs operational emission costs, sustaining structural growth." },
  { symbol: "BTC", name: "Bitcoin", score: 5, reason: "HEALTHY", velocity: "Stable", halfLife: "Infinite", sustainability: "0.95", trend: [5, 10, 2, -1, 15], icon: "https://s2.coinmarketcap.com/static/img/coins/64x64/1.png", drawdown: "-15.4%", summary: "Global reserve asset with massive decentralized security and deep structural liquidity across all market venues." },
];

export default function Home() {
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<any>(null);
  const [error, setError] = useState("");
  const [chatHistory, setChatHistory] = useState<{role: string, text: string}[]>([]);
  const [activeTab, setActiveTab] = useState("overview");
  const [overview, setOverview] = useState<any>(null);
  const [cases, setCases] = useState<Record<string, any>>({});
  const [overviewReady, setOverviewReady] = useState(false);
  const [casesReady, setCasesReady] = useState(false);
  const [homeTab, setHomeTab] = useState("explorer");
  const owner = useOwnerId();

  useEffect(() => {
    fetch("/api/overview").then(r => r.ok ? r.json() : null).then(setOverview).catch(() => setOverview(null)).finally(() => setOverviewReady(true));
    fetch("/api/cases").then(r => r.ok ? r.json() : null).then(d => {
      if (d?.cases) setCases(Object.fromEntries(d.cases.filter((c: any) => c.latest).map((c: any) => [c.symbol, c.latest])));
    }).catch(() => null).finally(() => setCasesReady(true));
  }, [result]);

  const watchCurrent = async () => {
    if (!result?.token || !owner) return;
    try { await addToWatchlist(owner, result.token); } catch { /* shown in Monitor tab */ }
    setActiveTab("monitor");
  };
  const [isReportOpen, setIsReportOpen] = useState(false);
  const recentUnique = (overview?.recent_investigations || []).filter((r: any, i: number, arr: any[]) => arr.findIndex((x: any) => x.symbol === r.symbol) === i);
  const openCase = (symbol: string) => { window.scrollTo({ top: 0, behavior: "smooth" }); performInvestigation(symbol); };

  const getSourceLink = (cause: any, result: any) => {
    if (!cause || !result) return null;
    if (cause.source_url) return cause.source_url;
    const source = cause.source || "";
    const lower = source.toLowerCase();
    if (lower.includes('blastscan')) {
      return 'https://blastscan.io/token/0xb1a5700fa2358173fe465e6ea4ff52e36e88e2ad#transactions';
    }
    if (lower.includes('scrollscan')) {
      return 'https://scrollscan.com/token/0xd29687c813d741e2f938f4ac377128810e217b1b#transactions';
    }
    if (lower.includes('cmc') || lower.includes('coinmarketcap')) {
      return result.identity?.slug ? `https://coinmarketcap.com/currencies/${result.identity.slug}/` : 'https://coinmarketcap.com/';
    }
    if (lower.includes('on-chain') || lower.includes('contract') || lower.includes('explorer')) {
      return result.links?.explorer || null;
    }
    if (lower.includes('social') || lower.includes('twitter') || lower.includes('x (')) {
      return result.links?.twitter || null;
    }
    if (lower.includes('website') || lower.includes('official')) {
      return result.links?.website || null;
    }
    return null;
  };

  // every investigation has its own address, so Back / Forward / reload / sharing behave like real pages
  const reqRef = useRef(0);
  const assetInUrl = () => (typeof window === "undefined" ? null : new URLSearchParams(window.location.search).get("asset"));
  const performInvestigation = async (raw: string, push = true) => {
    const symbolToSearch = String(raw || "").trim().toUpperCase();
    if (!symbolToSearch) return;
    if (push && assetInUrl() !== symbolToSearch) {
      // remember where the reader was on the home page, so Back returns them there
      if (!assetInUrl()) window.history.replaceState({ ...(window.history.state || {}), scrollY: window.scrollY }, "");
      window.history.pushState({ asset: symbolToSearch }, "", `/?asset=${encodeURIComponent(symbolToSearch)}`);
    }
    const id = ++reqRef.current;
    setQuery(symbolToSearch);
    setLoading(true);
    setError("");
    setResult(null);
    setChatHistory([]);
    setActiveTab("overview");

    try {
      const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || "";
      const res = await fetch(`${API_BASE_URL}/api/investigate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ symbol: symbolToSearch }),
      });

      const data = await res.json().catch(() => null);
      if (id !== reqRef.current) return; // the reader has moved on
      if (!res.ok || !data) {
        throw new Error(data?.detail || (res.status >= 500 ? "Forensic engine is unreachable or timed out. Please retry in a moment." : "Failed to investigate"));
      }
      
      setResult(data.data);
      if (new URLSearchParams(window.location.search).get("report") === "1") setIsReportOpen(true);
      setChatHistory([]);
    } catch (err: any) {
      if (id === reqRef.current) setError(err.message);
    } finally {
      if (id === reqRef.current) setLoading(false);
    }
  };

  const showHome = (scrollY?: number) => {
    reqRef.current++;
    setResult(null); setError(""); setLoading(false); setQuery("");
    if (scrollY !== undefined) setTimeout(() => window.scrollTo({ top: scrollY }), 30);
  };
  const goHome = () => {
    if (assetInUrl()) window.history.pushState({}, "", "/");
    showHome();
    window.scrollTo({ top: 0, behavior: "smooth" });
  };
  const investigateRef = useRef(performInvestigation);
  investigateRef.current = performInvestigation;
  useEffect(() => {
    // deep link: /?asset=LUNA opens that report directly
    const first = new URLSearchParams(window.location.search).get("asset");
    if (first) investigateRef.current(first, false);
    const onPop = (e: PopStateEvent) => {
      const a = new URLSearchParams(window.location.search).get("asset");
      if (a) investigateRef.current(a, false);
      else showHome(typeof e.state?.scrollY === "number" ? e.state.scrollY : undefined);
    };
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // bottom island (phones and tablets): it serves the page you are on. Switching products lives in the header,
  // so nothing here can carry you away from what you are reading.
  const onHome = !result && !loading && !error;
  const [inSections, setInSections] = useState(false);
  const [sectionsOpen, setSectionsOpen] = useState(false);
  useEffect(() => {
    if (!onHome) return;
    const el = document.getElementById("home-sections");
    if (!el) return;
    const io = new IntersectionObserver(([e]) => setInSections(e.isIntersecting || e.boundingClientRect.top < 0), { rootMargin: "0px 0px -60% 0px" });
    io.observe(el);
    return () => io.disconnect();
  }, [onHome]);
  const toHomeTab = (k: string) => {
    setHomeTab(k);
    window.setTimeout(() => document.getElementById("home-sections")?.scrollIntoView({ behavior: "smooth", block: "start" }), 30);
  };
  const toSearch = () => {
    if (onHome) {
      window.scrollTo({ top: 0, behavior: "smooth" });
      window.setTimeout(() => document.querySelector<HTMLInputElement>(".hero-search-input")?.focus({ preventScroll: true }), 380);
    } else document.querySelector<HTMLInputElement>(".hdr-input")?.focus();
  };
  const reportTabs = [
    { k: "overview", label: "Overview" }, { k: "market", label: "Market" }, { k: "liquidity", label: "Liquidity" },
    { k: "failure_graph", label: "Failure graph" }, { k: "evidence", label: "Evidence", count: result?.causes?.length },
    { k: "aif_engines", label: "AIF engines" }, { k: "monitor", label: "Monitor" }, { k: "methodology", label: "Method" },
  ];
  const openSection = (k: string) => {
    setActiveTab(k); setSectionsOpen(false);
    window.setTimeout(() => {
      const head = document.querySelector(".rs-head");
      if (head) window.scrollTo({ top: Math.max(0, head.getBoundingClientRect().bottom + window.scrollY - 40), behavior: "smooth" });
    }, 40);
  };
  const islandItems = onHome ? [
    { k: "search", label: "Search", icon: Icons.search, onClick: toSearch },
    { k: "explorer", label: "Cases", icon: Icons.cases, onClick: () => toHomeTab("explorer") },
    { k: "market", label: "Market", icon: Icons.market, onClick: () => toHomeTab("market") },
    { k: "monitor", label: "Watchlist", icon: Icons.watch, onClick: () => toHomeTab("monitor") },
  ] : result && !loading ? [
    { k: "back", label: "All cases", icon: Icons.back, onClick: () => goHome() },
    { k: "sections", label: "Sections", icon: Icons.sections, onClick: () => setSectionsOpen(true) },
    { k: "ask", label: "Ask", icon: Icons.ask, onClick: () => window.dispatchEvent(new Event("autopsy:ask")) },
    { k: "report", label: "Report", icon: Icons.report, onClick: () => setIsReportOpen(true) },
  ] : [
    { k: "back", label: "All cases", icon: Icons.back, onClick: () => goHome() },
    { k: "search", label: "Search", icon: Icons.search, onClick: toSearch },
  ];
  const islandActive = onHome ? (inSections ? (homeTab === "recent" ? "explorer" : homeTab) : "search") : sectionsOpen ? "sections" : undefined;

  const handleDownloadReport = () => {
    setIsReportOpen(true);
  };

  const handleInvestigate = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    performInvestigation(query);
  };

  const sendChat = async (input: string) => {
    setChatHistory(prev => [...prev, { role: "user", text: input }]);
    try {
      const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || "";
      const res = await fetch(`${API_BASE_URL}/api/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: input, token_context: result?.token }),
      });
      const data = await res.json().catch(() => null);
      if (!res.ok || !data?.reply) throw new Error("chat failed");
      setChatHistory(prev => [...prev, { role: "doctor", text: data.reply }]);
    } catch {
      setChatHistory(prev => [...prev, { role: "doctor", text: "The forensic engine did not answer. Your question is kept above; ask again in a moment." }]);
    }
  };

  const handleChat = async (e: React.FormEvent) => {
    e.preventDefault();
    const form = e.target as HTMLFormElement;
    const input = form.chat.value;
    if(!input) return;
    
    setChatHistory(prev => [...prev, { role: "user", text: input }]);
    form.chat.value = "";

    try {
      const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || "";
      const res = await fetch(`${API_BASE_URL}/api/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: input, token_context: result?.token }),
      });
      const data = await res.json().catch(() => null);
      if (!res.ok || !data?.reply) throw new Error("chat failed");
      setChatHistory(prev => [...prev, { role: "doctor", text: data.reply }]);
    } catch (err) {
      setChatHistory(prev => [...prev, { role: "doctor", text: "Connection error." }]);
    }
  };

  const formatCurrency = (val: number | null | undefined) => {
    if (val === null || val === undefined) return "$0.00";
    if (val >= 1e9) return `$${(val / 1e9).toFixed(2)}B`;
    if (val >= 1e6) return `$${(val / 1e6).toFixed(2)}M`;
    return `$${val.toLocaleString(undefined, {minimumFractionDigits: 2, maximumFractionDigits: 6})}`;
  };

  const formatPct = (val: number | null | undefined) => {
    if (val === null || val === undefined) return <span className="text-zinc-500 bg-zinc-800/10 px-2 py-1 rounded font-sans font-medium text-sm border border-transparent flex items-center gap-1 w-fit">0.00%</span>;
    const isPositive = val >= 0;
    const color = isPositive ? "text-emerald-400" : "text-[var(--color-winter-purple)]";
    const bg = isPositive ? "bg-emerald-500/10" : "bg-[var(--color-winter-purple)]/10";
    const sign = isPositive ? "▲" : "▼";
    return <span className={`${color} ${bg} px-2 py-1 rounded font-sans font-medium text-sm border border-transparent flex items-center gap-1 w-fit`}>{sign} {Math.abs(val).toFixed(2)}%</span>;
  };

  const getScoreColor = (score: number) => {
    if (score > 80) return "text-rose-600 border-rose-600 stroke-rose-600 shadow-rose-600";
    if (score > 60) return "text-[var(--color-winter-purple)] border-[var(--color-winter-purple)] stroke-[var(--color-winter-purple)] shadow-[var(--color-winter-purple)]";
    if (score > 40) return "text-amber-500 border-amber-500 stroke-amber-500 shadow-amber-500";
    if (score > 20) return "text-yellow-400 border-yellow-400 stroke-yellow-400 shadow-yellow-400";
    return "text-emerald-500 border-emerald-500 stroke-emerald-500 shadow-emerald-500";
  };

  const getBgColor = (score: number) => {
    if (score > 80) return "bg-fuchsia-950/20 border-fuchsia-900/50";
    if (score > 60) return "bg-fuchsia-950/10 border-fuchsia-900/30";
    if (score > 40) return "bg-amber-950/10 border-amber-900/30";
    return "bg-emerald-950/10 border-emerald-900/30";
  };

  return (
    <div className="has-island min-h-screen bg-transparent text-zinc-300 font-sans selection:bg-teal-900 selection:text-cyan-100 overflow-x-clip relative">
      <BackgroundEffects />
      {/* report and status views carry the same soft light as the opening band */}
      {(result || loading || error) && (
        <div className="page-light" aria-hidden="true">
          <AmbientLight />
          <div className="page-light-fade" />
        </div>
      )}

      {/* HEADER */}
      <header className="site-hdr bg-transparent p-4 sticky top-0 z-50 backdrop-blur-md border-b border-[#333333]" data-mode={onHome ? "home" : "report"}>
        <div className="max-w-[1400px] mx-auto flex items-center justify-between relative">
          <button type="button" className="site-logo flex items-center hover:opacity-80 transition-opacity" onClick={goHome} aria-label="Autopsy home">
            <img src="/autopsy-mark.png" alt="" width={633} height={192} className="site-logo-img" />
          </button>
          
          <div className="ps-slot"><ProductSwitch active="crypto" /></div>
          <form onSubmit={handleInvestigate} className={`flex w-full max-w-md relative group ${!result && !loading && !error ? "invisible" : ""}`} aria-hidden={!result && !loading && !error} inert={!result && !loading && !error}>
            <div className="absolute inset-y-0 left-0 flex items-center pl-3 pointer-events-none">
              <svg className="w-4 h-4 text-[#8a8f80] group-focus-within:text-[#f0ebdc] transition-colors" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z"></path></svg>
            </div>
            <input
              type="text"
              placeholder="Enter a ticker"
              aria-label="Ticker to investigate"
              className="hdr-input"
              value={query}
              onChange={(e) => setQuery(e.target.value.toUpperCase())}
            />
            <button type="submit" className="hdr-btn" disabled={loading}>
              {loading ? <><span className="hdr-spin" aria-hidden="true" />Working</> : "Execute"}
            </button>
          </form>
        </div>
      </header>

      <main className="max-w-[1400px] mx-auto p-4 md:p-6 mt-2 relative z-10">
          
        {/* Opening band: soft light on ink, film grain, one statement in the quiet centre */}
        {!result && !loading && !error && (
          <section className="hero-band relative -mt-6 mb-6 overflow-hidden" style={{ height: "min(88vh, 760px)", minHeight: 560 }}>
            <AmbientLight />
            <FadeImg src="/hero/hills.png" alt="" aria-hidden="true" className="hero-land" />
            <div className="hero-scrim" />
            <div className="hero-center">
              <h1 className="hero-line">
                <span className="block">We don&apos;t predict which crypto will fail.</span>
                <span className="block">We reconstruct why it does.</span>
              </h1>
              <p className="hero-attrib mt-5">From crypto failure analysis to continuous forensic intelligence.</p>
            </div>
            <div className="hero-search-pos">
              <form onSubmit={handleInvestigate} className="hero-search" role="search">
                <span className="hero-search-prompt" aria-hidden="true">›</span>
                <input
                  type="text"
                  value={query}
                  onChange={(e) => setQuery(e.target.value.toUpperCase())}
                  placeholder="Enter a ticker"
                  aria-label="Ticker to investigate"
                  autoComplete="off"
                  spellCheck={false}
                  className="hero-search-input"
                />
                <button type="submit" className="hero-search-btn" onClick={(e) => { if (!query.trim()) { e.preventDefault(); e.currentTarget.form?.querySelector("input")?.focus(); } }}>
                  Execute <span aria-hidden="true">→</span>
                </button>
              </form>
              <p className="hero-try">
                <span>Try</span>
                {["LUNA", "FTT", "SCR"].map(t => (
                  <button key={t} type="button" onClick={() => { setQuery(t); performInvestigation(t); }}>{t}</button>
                ))}
              </p>
            </div>
          </section>
        )}

        {/* HOME: stats, sections, explorer. One system with the opening band. */}
        <div className="hm">
          {!result && !loading && !error && (
            <>
              <StatsStrip ready={overviewReady && casesReady} overview={overview} cases={cases} onOpen={(k) => { setHomeTab(k); document.getElementById("home-sections")?.scrollIntoView({ behavior: "smooth", block: "start" }); }} />
              <div id="home-sections" className="scroll-mt-24">
                <SectionTabs active={homeTab} onChange={setHomeTab} tabs={[
                  { k: "explorer", label: "Explorer", count: EXPLORER_PROJECTS.length },
                  { k: "market", label: "Market today" },
                  { k: "monitor", label: "Monitor", count: overview?.counts?.watched_assets ?? 0 },
                  { k: "recent", label: "Recent", count: recentUnique.length },
                ]} />
              </div>

              {homeTab === "explorer" && <Explorer ready={casesReady} projects={EXPLORER_PROJECTS} cases={cases} onOpen={openCase} />}

              {/* Global market & ecosystem stress (spec 8.1) */}
              {homeTab === "market" && (
                <section className="hm-card hm-panel v3">
                  {overview?.market?.stress_index?.value != null ? (
                    <>
                      <div className="stat-row">
                        <Stat label="Stress index" value={overview.market.stress_index.value} sub={String(overview.market.stress_index.label || "").toLowerCase()} />
                        <Stat label="Total market cap" value={fmtUsd(overview.market.global?.total_market_cap)} sub={`${fmtPct(overview.market.global?.market_cap_change_24h_pct, 2)} 24h`} />
                      </div>
                      {overview.market.ecosystems?.length > 0 && <EcosystemList items={overview.market.ecosystems.slice(0, 6)} />}
                    </>
                  ) : (
                    <div className="hm-blank">
                      <p>Market context is waiting for data.</p>
                      <span>Global stress and sector breadth come from CoinMarketCap Pro and appear once the API key is set.</span>
                    </div>
                  )}
                </section>
              )}

              {homeTab === "monitor" && (
                <section className="hm-card hm-panel v3">
                  <MonitorPanel onInvestigate={openCase} />
                </section>
              )}

              {homeTab === "recent" && <Recent items={recentUnique.slice(0, 8)} onOpen={openCase} />}
            </>
          )}

          {loading && <Investigating symbol={query} />}
          {error && !loading && <Failed message={error} onRetry={() => performInvestigation(query, false)} onBack={goHome} />}
        </div>

        {/* Results Dashboard */}
        {result && !loading && (
          <div className="hm rs space-y-6">
            {/* REPORT HEADER: identity, live market numbers, sections */}
            <section className="rs-head hm-card">
              <div className="rs-top">
                <button type="button" className="rs-back" onClick={goHome}>
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true"><path d="M15 6l-6 6 6 6" /></svg>
                  All cases
                </button>
                <div className="rs-actions">
                  <button type="button" className="hm-btn-ghost" onClick={watchCurrent}>Watch</button>
                  <button type="button" className="hm-btn" onClick={handleDownloadReport}><span className="hidden sm:inline">Download report</span><span className="sm:hidden">Report</span></button>
                </div>
              </div>
              <div className="rs-identity">
                <span className="rs-logo">{result.logo ? <img src={result.logo} alt="" draggable={false} /> : result.token.charAt(0)}</span>
                <div className="rs-name">
                  <h2>{result.name} <em>{result.token}</em></h2>
                  <div className="rs-links">
                    <span>{String(result.category || "Token").replace(/^./, (c: string) => c.toUpperCase())}</span>
                    {result.links?.website && <a href={result.links.website} target="_blank" rel="noreferrer">Website ↗</a>}
                    {result.links?.twitter && <a href={result.links.twitter} target="_blank" rel="noreferrer">X ↗</a>}
                    {result.links?.explorer && <a href={result.links.explorer} target="_blank" rel="noreferrer">Explorer ↗</a>}
                  </div>
                </div>
                <div className="rs-score" data-band={result.score >= 90 ? "failed" : result.score >= 60 ? "risk" : result.score >= 40 ? "watch" : "healthy"}>
                  <span className="hm-stat-label">Death score</span>
                  <span className="rs-score-num"><CountUp value={String(result.score)} /><small>/100</small></span>
                </div>
              </div>
              {result.market_note && <p className="rs-market-note">{result.market_note}</p>}
              <div className="rs-metrics">
                <div><span className="hm-stat-label">Price</span><b>{money(result.raw_metrics.price, true)}</b><Delta value={result.raw_metrics.percent_change_24h} /></div>
                <div><span className="hm-stat-label">Market cap</span><b>{money(result.raw_metrics.market_cap)}</b><span className="rs-note">CoinMarketCap</span></div>
                <div><span className="hm-stat-label">24h volume</span><b>{money(result.raw_metrics.volume_24h)}</b><span className="rs-note">{result.raw_metrics.volume_24h != null && result.raw_metrics.market_cap > 0 ? `Volume / cap ${((result.raw_metrics.volume_24h / result.raw_metrics.market_cap) * 100).toFixed(2)}%` : "Not tracked"}</span></div>
                <div><span className="hm-stat-label">Trend</span><span className="rs-trend"><i>7d</i><Delta value={result.raw_metrics.percent_change_7d} /></span><span className="rs-trend"><i>30d</i><Delta value={result.raw_metrics.percent_change_30d} /></span></div>
              </div>
            </section>

            <AskPanel symbol={result.token} name={result.name} score={result.score} messages={chatHistory} onSend={sendChat} />

            <SectionTabs active={activeTab} onChange={setActiveTab} tabs={reportTabs} />

            {/* TAB CONTENT: OVERVIEW */}
            {activeTab === "overview" && <ReportOverview result={result} />}

            {/* AUTOPSY 3.0 TABS */}
            {activeTab === "market" && <MarketContextTab result={result} />}
            {activeTab === "liquidity" && <LiquidityTab result={result} onWatch={watchCurrent} />}
            {activeTab === "failure_graph" && <FailureGraphTab result={result} />}
            {activeTab === "monitor" && <MonitorPanel currentSymbol={result.token} history={result.investigation_history} onInvestigate={(s: string) => performInvestigation(s)} />}

            {/* TAB CONTENT: EVIDENCE */}
            {activeTab === "evidence" && (
              <section className="hm-card ev fade-in">
                <header className="ev-head">
                  <span className="hm-stat-label">Evidence</span>
                  <h3 className="ev-title">{result.causes.length} {result.causes.length === 1 ? "finding" : "findings"}</h3>
                </header>

                <div className="ev-list grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
                  {result.causes.map((cause: any, idx: number) => {
                    const isSevere = cause.title.includes("Severe") || cause.title.includes("Collapse") || cause.title.includes("Chronic") || cause.title.includes("Hazard");
                    return (
                      <div key={idx} data-severe={isSevere} className={`ev-item glass-card rounded-3xl p-6 relative overflow-hidden group hover:shadow-2xl transition-all duration-300 flex flex-col ${isSevere ? 'border-fuchsia-900/50 hover:border-[var(--color-winter-purple)]' : 'border-zinc-800 hover:border-zinc-600'}`}>
                        <div className="ev-deco absolute -right-4 -top-4 text-zinc-800 opacity-20 group-hover:opacity-40 transition-opacity pointer-events-none">
                          <svg className="w-24 h-24" fill="currentColor" viewBox="0 0 20 20"><path fillRule="evenodd" d="M18 10a8 8 0 11-16 0 8 8 0 0116 0zm-7-4a1 1 0 11-2 0 1 1 0 012 0zM9 9a1 1 0 000 2v3a1 1 0 001 1h1a1 1 0 100-2v-3a1 1 0 00-1-1H9z" clipRule="evenodd"></path></svg>
                        </div>
                        
                        <div className="relative z-10 flex-1 flex flex-col">
                          <span className="ev-kind" data-severe={isSevere}>{isSevere ? "Critical finding" : "Observation"}</span>
                          <h4 className="text-lg font-bold text-white mb-3 leading-tight">{cause.title}</h4>
                          <p className="text-sm text-zinc-400 mb-6 leading-relaxed flex-1">{cause.evidence}</p>
                          
                          {/* DYNAMIC DATA VISUALIZATION */}
                          {cause.data_viz && cause.data_viz.type !== 'none' && (
                            <div className="mb-6 bg-white/5 border border-[#333333] p-4 rounded-2xl">
                              
                              {/* Type 1: Volume vs Mcap Ratio */}
                              {cause.data_viz.type === 'volume_mcap_ratio' && (
                                <div>
                                  <div className="flex justify-between text-xs font-sans font-medium text-zinc-500 mb-2">
                                    <span>24h Vol: {formatCurrency(cause.data_viz.volume)}</span>
                                    <span>MCap: {formatCurrency(cause.data_viz.mcap)}</span>
                                  </div>
                                  <div className="w-full bg-zinc-800 rounded-full h-2.5 mb-1 overflow-hidden flex">
                                    <div className={`h-2.5 rounded-full ${cause.data_viz.ratio < 5 ? 'bg-[var(--color-winter-purple)]' : 'bg-emerald-500'}`} style={{ width: `${Math.min(cause.data_viz.ratio, 100)}%` }}></div>
                                  </div>
                                  <div className="text-right text-[10px] font-sans font-medium text-[var(--color-winter-green)]">{cause.data_viz.ratio.toFixed(2)}% Ratio</div>
                                </div>
                              )}

                              {/* Type 2: Trend Bars */}
                              {cause.data_viz.type === 'trend_bars' && (
                                <div className="space-y-3">
                                  {cause.data_viz.trends.map((t: any, i: number) => (
                                    <div key={i}>
                                      <div className="flex justify-between text-xs font-sans font-medium mb-1">
                                        <span className="text-zinc-500">{t.label}</span>
                                        <span className={t.val >= 0 ? "text-emerald-500" : "text-[var(--color-winter-purple)]"}>{t.val.toFixed(2)}%</span>
                                      </div>
                                      <div className="w-full bg-zinc-800 h-1.5 rounded-full overflow-hidden flex">
                                        {/* Midpoint is 50%, so we offset based on value */}
                                        <div className="w-1/2 flex justify-end">
                                          {t.val < 0 && <div className="h-full bg-[var(--color-winter-purple)] rounded-l-full" style={{ width: `${Math.min(Math.abs(t.val), 100)}%` }}></div>}
                                        </div>
                                        <div className="w-1/2 flex justify-start">
                                          {t.val > 0 && <div className="h-full bg-emerald-500 rounded-r-full" style={{ width: `${Math.min(t.val, 100)}%` }}></div>}
                                        </div>
                                      </div>
                                    </div>
                                  ))}
                                </div>
                              )}

                              {/* Type 3: FDV vs Mcap Compare */}
                              {cause.data_viz.type === 'fdv_mcap_compare' && (
                                <div className="space-y-3">
                                  <div>
                                    <div className="flex justify-between text-xs font-sans font-medium mb-1">
                                      <span className="text-zinc-500">Market Cap</span>
                                      <span className="text-zinc-300">{formatCurrency(cause.data_viz.mcap)}</span>
                                    </div>
                                    <div className="w-full bg-zinc-800 h-2 rounded-full overflow-hidden">
                                      <div className="bg-[var(--color-winter-green)] h-full" style={{ width: `${(cause.data_viz.mcap / Math.max(cause.data_viz.fdv, 1)) * 100}%` }}></div>
                                    </div>
                                  </div>
                                  <div>
                                    <div className="flex justify-between text-xs font-sans font-medium mb-1">
                                      <span className="text-zinc-500">FDV (Fully Diluted)</span>
                                      <span className="text-[var(--color-winter-purple)]">{formatCurrency(cause.data_viz.fdv)}</span>
                                    </div>
                                    <div className="w-full bg-zinc-800 h-2 rounded-full overflow-hidden">
                                      <div className="bg-[var(--color-winter-purple)] h-full w-full"></div>
                                    </div>
                                  </div>
                                </div>
                              )}
                            </div>
                          )}
                          
                          {(() => {
                            const sourceLink = getSourceLink(cause, result);
                            return sourceLink ? (
                              <a href={sourceLink} target="_blank" rel="noopener noreferrer" className="flex items-center space-x-2 bg-[#1c1d1c] border border-[#333333] px-3 py-2 rounded text-xs text-[var(--color-winter-green)] hover:bg-[var(--color-winter-green)] hover:text-black transition-colors font-sans font-medium mt-auto cursor-pointer">
                                <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0-6L10 14"></path></svg>
                                <span>SOURCE: {cause.source}</span>
                              </a>
                            ) : (
                              <div className="flex items-center space-x-2 bg-[#1c1d1c] border border-[#333333] px-3 py-2 rounded text-xs text-[var(--color-winter-green)] font-sans font-medium mt-auto">
                                <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M19 11H5m14 0a2 2 0 012 2v6a2 2 0 01-2 2H5a2 2 0 01-2-2v-6a2 2 0 012-2m14 0V9a2 2 0 00-2-2M5 11V9a2 2 0 012-2m0 0V5a2 2 0 012-2h6a2 2 0 012 2v2M7 7h10"></path></svg>
                                <span>SOURCE: {cause.source}</span>
                              </div>
                            );
                          })()}
                        </div>
                      </div>
                    )
                  })}
                </div>
              </section>
            )}

                        {/* TAB CONTENT: AIF ENGINES */}
            {activeTab === "aif_engines" && (
              <div className="aif border border-[#333333] bg-[#1c1d1c] p-8 animate-in fade-in slide-in-from-right-8 duration-500 space-y-8">
                <div className="flex items-center justify-between border-b border-[#333333] pb-4">
                  <h3 className="text-lg font-mono font-bold text-white tracking-widest flex items-center gap-3 uppercase">
                    <span className="w-2.5 h-2.5 rounded-full bg-[var(--color-winter-green)] animate-pulse"></span>
                    AIF Scientific Multi-Engine Matrix
                  </h3>
                  <span className="px-3 py-1 bg-[#252825] border border-[#3e403e] rounded text-xs font-mono text-[var(--color-winter-green)]">
                    5 Active Analytical Engines
                  </span>
                </div>

                {/* 1. AIF-01 & AIF-02 Row */}
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                  {/* AIF-01 Change Points */}
                  <div className="bg-[#212321] border border-[#333333] p-5 rounded">
                    <div className="flex justify-between items-center mb-3">
                      <span className="text-xs font-mono font-bold text-[var(--color-winter-green)] uppercase">AIF-01: Temporal Change-Point Inception</span>
                      <span className="text-[10px] font-mono text-zinc-500">STATISTICAL ENGINE</span>
                    </div>
                    <div className="space-y-3">
                      {(result.aif_framework?.change_points || []).map((cp: any, idx: number) => (
                        <div key={idx} className="bg-[#181a18] p-3 rounded border border-[#2b2d2b] text-xs">
                          <div className="flex justify-between text-zinc-400 font-mono mb-1">
                            <span className="text-white font-bold">{cp.timing}</span>
                            <span className="text-[var(--color-winter-green)]">{cp.confidence}</span>
                          </div>
                          <div className="text-zinc-300 font-bold mb-1">{cp.signal}</div>
                          <p className="text-zinc-500 text-[11px] leading-relaxed">{cp.description}</p>
                        </div>
                      ))}
                    </div>
                  </div>

                  {/* AIF-02 Network Dependency */}
                  <div className="bg-[#212321] border border-[#333333] p-5 rounded flex flex-col justify-between">
                    <div>
                      <div className="flex justify-between items-center mb-3">
                        <span className="text-xs font-mono font-bold text-[var(--color-winter-purple)] uppercase">AIF-02: Network Dependency & Graph Fragility</span>
                        <span className="text-[10px] font-mono text-zinc-500">GRAPH ENGINE</span>
                      </div>
                      <div className="flex justify-between items-center bg-[#181a18] p-4 rounded border border-[#2b2d2b] mb-4">
                        <div>
                          <span className="text-[11px] font-mono text-zinc-500 block">COMPOSITE FRAGILITY</span>
                          <span className="text-2xl font-mono font-bold text-[var(--color-winter-purple)]">
                            {result.aif_framework?.network_fragility?.fragility_score ?? "N/A"} / 100
                          </span>
                        </div>
                        <div className="text-right">
                          <span className="text-[11px] font-mono text-zinc-500 block">TOP LP POOL CONCENTRATION</span>
                          <span className="text-lg font-mono font-bold text-white">
                            {result.aif_framework?.network_fragility?.estimated_top_lp_concentration ?? "N/A"}
                          </span>
                        </div>
                      </div>
                    </div>
                    <div className="space-y-2">
                      {(result.aif_framework?.network_fragility?.critical_nodes || []).map((node: any, idx: number) => (
                        <div key={idx} className="bg-[#181a18] p-2.5 rounded border border-[#2b2d2b] text-xs flex justify-between items-center">
                          <span className="text-zinc-300 font-mono">{node.node_type}</span>
                          <span className="text-red-400 font-mono text-[10px] font-bold">{node.risk_level}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>

                {/* 2. AIF-03 & AIF-04 Row */}
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                  {/* AIF-03 State Vector */}
                  <div className="bg-[#212321] border border-[#333333] p-5 rounded">
                    <div className="flex justify-between items-center mb-3">
                      <span className="text-xs font-mono font-bold text-[var(--color-winter-green)] uppercase">AIF-03: 6D Normalized State Space</span>
                      <span className="text-[10px] font-mono text-zinc-500">GEOMETRY ENGINE</span>
                    </div>
                    <div className="grid grid-cols-3 gap-2 mb-4">
                      {Object.entries(result.aif_framework?.state_transition?.state_vector || {}).map(([dim, val]: [string, any]) => (
                        <div key={dim} className="bg-[#181a18] p-2 rounded border border-[#2b2d2b] text-center">
                          <span className="text-[9px] font-mono text-zinc-500 block truncate">{dim.split(' ')[0]}</span>
                          <span className="text-sm font-mono font-bold text-white">{val ?? "N/A"}</span>
                        </div>
                      ))}
                    </div>
                    <div className="bg-[#181a18] p-3 rounded border border-[#2b2d2b] text-xs">
                      <div className="flex justify-between font-mono mb-1">
                        <span className="text-[var(--color-winter-green)] font-bold">Cross-Domain Divergence:</span>
                        <span className="text-white font-bold">{result.aif_framework?.state_transition?.cross_domain_divergence_score ?? "N/A"} / 100</span>
                      </div>
                      <p className="text-zinc-400 text-[11px] leading-relaxed">{result.aif_framework?.state_transition?.divergence_narrative}</p>
                    </div>
                  </div>

                  {/* AIF-04 Counterfactual Failure Decomposition */}
                  <div className="bg-[#212321] border border-[#333333] p-5 rounded">
                    <div className="flex justify-between items-center mb-3">
                      <span className="text-xs font-mono font-bold text-red-400 uppercase">AIF-04: Counterfactual Failure Origin</span>
                      <span className="text-[10px] font-mono text-zinc-500">CAUSAL INFERENCE</span>
                    </div>
                    <div className="grid grid-cols-2 gap-3 mb-3">
                      <div className="bg-[#181a18] p-3 rounded border border-[#2b2d2b]">
                        <span className="text-[10px] font-mono text-zinc-500 block">ENDOGENOUS PROTOCOL DEFICIT</span>
                        <span className="text-xl font-mono font-bold text-red-400">
                          {result.aif_framework?.counterfactual?.endogenous_failure_contribution ?? "N/A"}
                        </span>
                      </div>
                      <div className="bg-[#181a18] p-3 rounded border border-[#2b2d2b]">
                        <span className="text-[10px] font-mono text-zinc-500 block">EXOGENOUS MACRO SHOCK</span>
                        <span className="text-xl font-mono font-bold text-zinc-300">
                          {result.aif_framework?.counterfactual?.macro_market_contribution ?? "N/A"}
                        </span>
                      </div>
                    </div>
                    <p className="text-zinc-400 text-xs bg-[#181a18] p-3 rounded border border-[#2b2d2b] leading-relaxed">
                      {result.aif_framework?.counterfactual?.explanation}
                    </p>
                  </div>
                </div>

                {/* 3. AIF-05 Survival Intelligence */}
                <div className="bg-[#212321] border border-[#333333] p-5 rounded">
                  <div className="flex justify-between items-center mb-3">
                    <span className="text-xs font-mono font-bold text-[var(--color-winter-green)] uppercase">AIF-05: Survival Knowledge & Archetypal Takeaways</span>
                    <span className="text-[10px] font-mono text-zinc-500">KNOWLEDGE REPOSITORY</span>
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 mb-4 text-xs font-mono">
                    <div className="bg-[#181a18] p-3 rounded border border-[#2b2d2b]">
                      <span className="text-zinc-500 block">CLOSEST ARCHETYPE</span>
                      <span className="text-white font-bold text-sm mt-0.5 block">{result.aif_framework?.survival_intelligence?.closest_archetype}</span>
                    </div>
                    <div className="bg-[#181a18] p-3 rounded border border-[#2b2d2b]">
                      <span className="text-zinc-500 block">PATTERN MATCH</span>
                      <span className="text-[var(--color-winter-purple)] font-bold text-sm mt-0.5 block">{result.aif_framework?.survival_intelligence?.failure_pattern_match}</span>
                    </div>
                    <div className="bg-[#181a18] p-3 rounded border border-[#2b2d2b]">
                      <span className="text-zinc-500 block">EUCLIDEAN SIMILARITY</span>
                      <span className="text-[var(--color-winter-green)] font-bold text-sm mt-0.5 block">{result.aif_framework?.survival_intelligence?.similarity_score}</span>
                    </div>
                  </div>
                  <div className="space-y-2">
                    <div className="text-xs font-mono text-zinc-400 font-bold uppercase">Survival Engineering Guidelines for Builders:</div>
                    {(result.aif_framework?.survival_intelligence?.actionable_lessons || []).map((l: any, i: number) => (
                      <div key={i} className="bg-[#181a18] p-3 rounded border border-[#2b2d2b] text-xs">
                        <span className="text-white font-mono font-bold block mb-0.5">{l.rule}</span>
                        <p className="text-zinc-400">{l.guidance}</p>
                      </div>
                    ))}
                  </div>
                </div>

              </div>
            )}

              {/* TAB CONTENT: METHODOLOGY */}
            {activeTab === "methodology" && (
              <div className="border border-[#333333] rounded-none bg-[#1c1d1c] p-8 animate-in fade-in slide-in-from-right-8 duration-500">
                <div className="flex items-center justify-between mb-8 border-b border-[#333333] pb-4">
                  <h3 className="text-lg font-blender text-white tracking-widest flex items-center gap-3 uppercase">
                    <svg className="w-5 h-5 text-[var(--color-winter-green)]" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z"></path></svg>
                    DATA CORRELATION & METHODOLOGY
                  </h3>
                </div>

                <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
                  {/* Left Column: Telemetry & Sources */}
                  <div className="space-y-6">
                    <div>
                      <h4 className="text-sm font-bold text-[var(--color-winter-green)] mb-3 tracking-widest uppercase font-blender">Data Sources</h4>
                      <p className="text-sm text-[#ececec] font-sans leading-relaxed">
                        Data is aggregated via the <span className="font-mono text-white bg-white/10 px-1 rounded">CoinMarketCap API</span>. We fetch identity mappings, live quotes, historical order-book depth, and on-chain DEX metrics (liquidity pairs, holder counts, honeypot analysis, buy/sell taxes).
                      </p>
                    </div>

                    <div>
                      <h4 className="text-sm font-bold text-[var(--color-winter-green)] mb-3 tracking-widest uppercase font-blender">Raw Telemetry Sourced</h4>
                      <div className="telemetry grid grid-cols-2 gap-2">
                        {Object.entries(result.raw_metrics || {}).map(([key, val], idx) => (
                          <div key={idx} className="bg-[#252725] p-3 border border-[#333333] flex flex-col">
                            <span className="text-[10px] text-[#888888] font-mono uppercase">{key.replace(/^percent_change_/, "change ").replace(/_/g, " ")}</span>
                            <span className="text-sm font-blender text-white">
                              {val === null || val === undefined ? "—" : typeof val === 'number' && key.includes('percent') 
                                ? val.toFixed(2) + '%' 
                                : typeof val === 'number' 
                                  ? (val > 1000 ? val.toLocaleString(undefined, {maximumFractionDigits: 0}) : val.toLocaleString())
                                  : String(val)}
                            </span>
                          </div>
                        ))}
                      </div>
                    </div>
                  </div>

                  {/* Right Column: Engine Logic */}
                  <div className="space-y-6">
                    <div>
                      <h4 className="text-sm font-bold text-[var(--color-winter-green)] mb-3 tracking-widest uppercase font-blender">Correlation Analysis Engine</h4>
                      <p className="text-sm text-[#888888] font-sans leading-relaxed mb-4">
                        The Autopsy Score Engine performs a 3-Layer diagnostic analysis to compute the final Death Score. We do not rely on isolated metrics; instead, we analyze structural relationships between momentum, depth, and sentiment.
                      </p>
                      
                      <ul className="space-y-4">
                        <li className="bg-[#252725] p-4 border-l-2 border-[var(--color-winter-purple)]">
                          <h5 className="font-bold text-white text-sm mb-1 uppercase tracking-wider font-blender">1. Market Dynamics (Volume/Mcap Ratio)</h5>
                          <p className="text-xs text-[#888888]">We cross-reference 24h trading volume against Market Capitalization. A chronically low ratio indicates heavy supply overhang, wash trading, and 'ghost chain' properties.</p>
                        </li>
                        <li className="bg-[#252725] p-4 border-l-2 border-[var(--color-winter-green)]">
                          <h5 className="font-bold text-white text-sm mb-1 uppercase tracking-wider font-blender">2. Liquidity Exhaustion</h5>
                          <p className="text-xs text-[#888888]">Liquidity depth is evaluated relative to market cap. If less than 1% of the asset's value is backed by actual DEX/CEX liquidity, a death spiral is imminent upon any sell pressure.</p>
                        </li>
                        <li className="bg-[#252725] p-4 border-l-2 border-[#ff3333]">
                          <h5 className="font-bold text-white text-sm mb-1 uppercase tracking-wider font-blender">3. Structural Decay (Drawdown Matrix)</h5>
                          <p className="text-xs text-[#888888]">We evaluate continuous drawdown over 7d, 30d, 60d, and 90d periods. Persistent decay without mean reversion confirms terminal holder capitulation.</p>
                        </li>
                      </ul>
                    </div>
                  </div>
                </div>
              </div>
            )}

            {activeTab === "methodology" && <div className="mt-6"><MethodologyPanel result={result} /></div>}


          </div>
        )}
      </main>

      <style jsx global>{`
        .custom-scrollbar::-webkit-scrollbar {
          width: 6px;
        }
        .custom-scrollbar::-webkit-scrollbar-track {
          background: rgba(24, 24, 27, 0.5); 
          border-radius: 4px;
        }
        .custom-scrollbar::-webkit-scrollbar-thumb {
          background: rgba(63, 63, 70, 0.8); 
          border-radius: 4px;
        }
        .custom-scrollbar::-webkit-scrollbar-thumb:hover {
          background: rgba(113, 113, 122, 1); 
        }
      `}</style>

      {/* the footer belongs to the home page only: reports, loading and errors end with their content */}
      {!result && !loading && !error && <div className="max-w-[1400px] mx-auto px-4 md:px-6 relative z-10"><SiteFooter product="crypto" /></div>}
      <ReportModal isOpen={isReportOpen} onClose={() => setIsReportOpen(false)} result={result} />
      <BottomIsland items={islandItems} active={islandActive} label={onHome ? "Home" : "Report"} />
      {sectionsOpen && result && (
        <SectionsSheet tabs={reportTabs} active={activeTab} onPick={openSection} onClose={() => setSectionsOpen(false)} />
      )}
    </div>
  );
}