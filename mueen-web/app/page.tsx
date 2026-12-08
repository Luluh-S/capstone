import { Noto_Naskh_Arabic, Aref_Ruqaa, Aref_Ruqaa_Ink, Caveat } from "next/font/google";
import Landing from "@/components/Landing";
import "./landing.css";

// document-style font for the memo paper and the official article text
const naskh = Noto_Naskh_Arabic({ subsets: ["arabic"], weight: ["400", "700"], variable: "--font-naskh", display: "swap" });
// handwriting: Ruqʿah for Arabic margin notes, Caveat for English
const ruqaa = Aref_Ruqaa({ subsets: ["arabic"], weight: ["400", "700"], variable: "--font-ruqaa", display: "swap" });
// color "ink" version of Ruqʿah for pen notes on light sections, used only where color fonts are supported
const ruqaaInk = Aref_Ruqaa_Ink({ subsets: ["arabic"], weight: ["400"], variable: "--font-ruqaa-ink", display: "swap", preload: false });
const caveat = Caveat({ subsets: ["latin"], weight: ["500", "700"], variable: "--font-caveat", display: "swap" });

export default function Page() {
  return (
    <div className={`${naskh.variable} ${ruqaa.variable} ${ruqaaInk.variable} ${caveat.variable}`}>
      <Landing />
    </div>
  );
}
