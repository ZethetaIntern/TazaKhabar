import { motion, useScroll, useTransform } from "motion/react";
import { useEffect, useRef, useState } from "react";
import BlurText from "./BlurText";
import { supabase } from "../lib/supabase";
import SourceLogoStrip from "./SourceLogoStrip";

export default function NewsDashboardWindow() {
  const ref = useRef(null);

  const [news, setNews] = useState([]);
  const [selected, setSelected] = useState(null);
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(true);

  /* ======================
     FETCH DATA
  ====================== */
  useEffect(() => {
    let isMounted = true;

    const fetchNews = async () => {
      try {
        const { data: emergingFiltered } = await supabase
          .from("emerging_news")
          .select("content_hash, title, topic_id, source, emergence_flag")
          .in("emergence_flag", [
            "viral_emerging",
            "emerging",
            "viral_social_only",
            "social_only"
          ]);

        const emerging =
          Array.isArray(emergingFiltered) && emergingFiltered.length > 0
            ? emergingFiltered
            : (
                await supabase
                  .from("emerging_news")
                  .select("content_hash, title, topic_id, source, emergence_flag")
              ).data;

        if (!Array.isArray(emerging) || emerging.length === 0) {
          setLoading(false);
          return;
        }

        const normalized = emerging.map(e => ({
          ...e,
          topic_id: Number(e.topic_id)
        }));

        const contentHashes = normalized.map(e => e.content_hash);
        const topicIds = [...new Set(normalized.map(e => e.topic_id))];

        const { data: articles } = await supabase
          .from("news_articles")
          .select("content_hash, text, url")
          .in("content_hash", contentHashes);

        const { data: topics } = await supabase
          .from("topic_metadata")
          .select("topic_id, label")
          .in("topic_id", topicIds);

        const articleMap = new Map(
          (articles || []).map(a => [a.content_hash, a])
        );

        const topicMap = new Map(
          (topics || []).map(t => [Number(t.topic_id), t.label])
        );

        const formatted = normalized.map(item => ({
          id: item.content_hash,
          title: item.title,
          text: articleMap.get(item.content_hash)?.text || "",
          url: articleMap.get(item.content_hash)?.url || "",
          topic_label: topicMap.get(item.topic_id) || "Unknown Topic",
          emergenceFlag: item.emergence_flag,
          source: item.source
        }));

        if (isMounted) {
          setNews(formatted);
          setSelected(formatted[0]);
          setLoading(false);
        }
      } catch (err) {
        console.error("fetchNews error:", err);
        setLoading(false);
      }
    };

    fetchNews();
    return () => (isMounted = false);
  }, []);

  /* ======================
     SCROLL ZOOM (FIXED & LOCKED)
  ====================== */
  const { scrollYProgress } = useScroll({
    target: ref,
    offset: ["start 95%", "start 50%"]
  });

  const scale = useTransform(
    scrollYProgress,
    [0, 1],
    [0.85, 1]
  );

  const y = useTransform(
    scrollYProgress,
    [0, 1],
    [80, 0]
  );

  /* ======================
     FILTER
  ====================== */
  const filteredNews = news.filter(n =>
    n.title.toLowerCase().includes(query.toLowerCase())
  );

  if (loading || !selected) {
    return (
      <div className="text-white text-center mt-40">
        Loading emerging narratives…
      </div>
    );
  }

  /* ======================
     UI
  ====================== */
  return (
    <motion.section
      ref={ref}
      style={{ scale, y }}
      className="relative mx-auto mt-32 mb-64 w-[96%] max-w-[92rem] rounded-[38px]"
    >
      <div className="relative bg-black rounded-[36px] border border-white/10">

        {/* HEADER */}
        <div className="px-16 py-12 border-b border-white/10">
          <BlurText
            text="News Intelligence"
            animateBy="words"
            direction="top"
            delay={60}
            className="text-3xl font-semibold text-white"
          />

          <input
            value={query}
            onChange={e => setQuery(e.target.value)}
            placeholder="Search emerging news…"
            className="mt-6 w-full max-w-xl rounded-xl bg-white/5 border border-white/10 px-5 py-3 text-sm text-white outline-none"
          />
        </div>

        <div className="grid xl:grid-cols-3 gap-8 px-16 py-10">

          {/* LEFT LIST - SCROLLABLE */}
          <div className="space-y-3 max-h-[600px] overflow-y-auto pr-4 scrollbar-thin scrollbar-thumb-white/20 scrollbar-track-transparent">
            {filteredNews.map((item, idx) => (
              <button
                key={item.id}
                onClick={() => setSelected(item)}
                className={`w-full text-left rounded-xl px-5 py-4 border transition
                  ${
                    selected.id === item.id
                      ? "bg-white/10 border-white/30"
                      : "bg-white/5 border-white/10 hover:bg-white/10"
                  }`}
              >
                <div className="flex items-start gap-3">
                  <span className="text-xs text-white/40 mt-0.5 flex-shrink-0">
                    {String(idx + 1).padStart(2, "0")}
                  </span>
                  <span className="text-sm text-white line-clamp-2">{item.title}</span>
                </div>
              </button>
            ))}
          </div>

          {/* RIGHT DETAIL - SCROLLABLE */}
          <div className="xl:col-span-2 max-h-[600px] overflow-y-auto pr-4 scrollbar-thin scrollbar-thumb-white/20 scrollbar-track-transparent">
            <div className="space-y-6">
              <BlurText
                text={selected.title}
                animateBy="words"
                direction="top"
                delay={40}
                className="text-2xl font-semibold text-white"
              />

              <div className="flex flex-wrap gap-2">
                <span className="px-3 py-1.5 rounded-full bg-white/5 border border-white/10 text-xs text-white/80">
                  {selected.topic_label}
                </span>
                <span className="px-3 py-1.5 rounded-full bg-white/5 border border-white/10 text-xs text-white/80">
                  {selected.emergenceFlag}
                </span>
                <span className="px-3 py-1.5 rounded-full bg-white/5 border border-white/10 text-xs text-white/80">
                  {selected.source}
                </span>
              </div>

              <p className="text-white/70 leading-relaxed text-sm">
                {selected.text || "No description available."}
              </p>

              {selected.url && (
                <a
                  href={selected.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-block px-6 py-3 rounded-xl bg-white/10 border border-white/20 text-sm text-white hover:bg-white/20 transition"
                >
                  Read Full Article →
                </a>
              )}
            </div>
          </div>
        </div>
      </div>

      <style jsx>{`
        .scrollbar-thin::-webkit-scrollbar {
          width: 6px;
        }
        .scrollbar-thin::-webkit-scrollbar-track {
          background: transparent;
        }
        .scrollbar-thin::-webkit-scrollbar-thumb {
          background: rgba(255, 255, 255, 0.2);
          border-radius: 3px;
        }
        .scrollbar-thin::-webkit-scrollbar-thumb:hover {
          background: rgba(255, 255, 255, 0.3);
        }
      `}</style>
      <SourceLogoStrip />
    </motion.section>
  );
}