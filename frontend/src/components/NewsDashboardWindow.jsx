import {
    motion,
    useScroll,
    useTransform,
    AnimatePresence
  } from "motion/react";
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
       AUTO ROTATION
    ====================== */
    const [autoPlay, setAutoPlay] = useState(true);
    const autoIndexRef = useRef(0);
  
    /* ======================
       FETCH DATA
    ====================== */
    useEffect(() => {
      let mounted = true;
  
      const fetchNews = async () => {
        try {
          const { data: emerging } = await supabase
            .from("emerging_news")
            .select("content_hash, title, topic_id, source, emergence_flag");
  
          if (!Array.isArray(emerging) || emerging.length === 0) {
            setLoading(false);
            return;
          }
  
          const hashes = emerging.map(d => d.content_hash);
          const topicIds = [...new Set(emerging.map(d => Number(d.topic_id)))];
  
          const { data: articles } = await supabase
            .from("news_articles")
            .select("content_hash, text, url")
            .in("content_hash", hashes);
  
          const { data: topics } = await supabase
            .from("topic_metadata")
            .select("topic_id, summary")
            .in("topic_id", topicIds);
  
          const articleMap = new Map(
            (articles || []).map(a => [a.content_hash, a])
          );
  
          const topicSummaryMap = new Map(
            (topics || []).map(t => [Number(t.topic_id), t.summary])
          );
  
          const formatted = emerging.map(item => ({
            id: item.content_hash,
            title: item.title,
            text: articleMap.get(item.content_hash)?.text || "",
            url: articleMap.get(item.content_hash)?.url || "",
            topic_summary:
              topicSummaryMap.get(Number(item.topic_id)) ||
              "No topic summary available.",
            emergenceFlag: item.emergence_flag,
            source: item.source
          }));
  
          if (mounted) {
            setNews(formatted);
            setSelected(formatted[0]);
            setLoading(false);
          }
        } catch (err) {
          console.error(err);
          setLoading(false);
        }
      };
  
      fetchNews();
      return () => (mounted = false);
    }, []);
  
    /* ======================
       SCROLL SCALE
    ====================== */
    const { scrollYProgress } = useScroll({
      target: ref,
      offset: ["start end", "end start"]
    });
  
    const scale = useTransform(scrollYProgress, [0, 0.5, 1], [0.85, 1, 0.85]);
    const y = useTransform(scrollYProgress, [0, 0.5, 1], [120, 0, 120]);
  
    /* ======================
       FILTER
    ====================== */
    const filteredNews = news.filter(n =>
      n.title.toLowerCase().includes(query.toLowerCase())
    );
  
    /* ======================
       AUTO ROTATE (⏱️ 10s VIEW TIME)
    ====================== */
    useEffect(() => {
      if (!autoPlay || filteredNews.length === 0) return;
  
      const interval = setInterval(() => {
        autoIndexRef.current =
          (autoIndexRef.current + 1) % filteredNews.length;
        setSelected(filteredNews[autoIndexRef.current]);
      }, 10000); // 🔥 10 seconds
  
      return () => clearInterval(interval);
    }, [autoPlay, filteredNews]);
  
    /* ======================
       RESET ON SEARCH
    ====================== */
    useEffect(() => {
      autoIndexRef.current = 0;
      if (filteredNews.length > 0) {
        setSelected(filteredNews[0]);
      }
    }, [query]);
  
    /* ======================
       RESUME AUTOPLAY
    ====================== */
    useEffect(() => {
      if (!autoPlay) {
        const t = setTimeout(() => setAutoPlay(true), 15000);
        return () => clearTimeout(t);
      }
    }, [autoPlay]);
  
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
        id="news-dashboard"
        ref={ref}
        style={{ scale, y }}
        className="relative mx-auto mt-32 mb-64 w-[96%] max-w-[92rem]"
      >
        <div className="rounded-[36px] bg-black border border-white/10">
  
          {/* HEADER */}
          <div className="px-16 py-12 border-b border-white/10">
            <BlurText
              text="News Intelligence"
              animateBy="sentence"
              direction="top"
              className="text-3xl font-semibold text-white"
            />
  
            <input
              value={query}
              onChange={e => {
                setQuery(e.target.value);
                setAutoPlay(false);
              }}
              placeholder="Search emerging news…"
              className="mt-6 w-full max-w-xl rounded-xl bg-white/5 border border-white/10 px-5 py-3 text-sm text-white outline-none"
            />
          </div>
  
          <div className="grid xl:grid-cols-3 gap-8 px-16 py-10">
  
            {/* LEFT LIST */}
            <div className="space-y-3 max-h-[600px] overflow-y-auto pr-4">
              {filteredNews.map((item, idx) => (
                <button
                  key={item.id}
                  onClick={() => {
                    setSelected(item);
                    autoIndexRef.current = idx;
                    setAutoPlay(false);
                  }}
                  className={`w-full text-left rounded-xl px-5 py-4 border transition
                    ${
                      selected.id === item.id
                        ? "bg-white/10 border-white/30"
                        : "bg-white/5 border-white/10 hover:bg-white/10"
                    }`}
                >
                  <BlurText
                    text={item.title}
                    animateBy="sentence"
                    className="text-sm text-white line-clamp-2"
                  />
                </button>
              ))}
            </div>
  
            {/* RIGHT DETAIL */}
            <div className="xl:col-span-2 max-h-[600px] overflow-y-auto pr-4">
              <AnimatePresence mode="wait">
                <motion.div
                  key={selected.id}
                  initial={{ opacity: 0, y: 16 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -16 }}
                  transition={{ duration: 0.35, ease: "easeOut" }}
                  className="space-y-6"
                >
                  <BlurText
                    text={selected.title}
                    animateBy="sentence"
                    direction="top"
                    className="text-2xl font-semibold text-white"
                  />
  
                  {/* 🔹 SUMMARY BOX */}
                  <div className="rounded-xl bg-white/5 border border-white/10 p-5 space-y-2">
                    <span className="text-[11px] tracking-wider uppercase text-white/50">
                      Summary
                    </span>
                    <p className="text-sm text-white/80 leading-relaxed">
                      {selected.topic_summary}
                    </p>
                  </div>
  
                  <div className="flex flex-wrap gap-2">
                    <span className="px-3 py-1.5 rounded-full bg-white/5 border border-white/10 text-xs text-white/80">
                      {selected.emergenceFlag}
                    </span>
                    <span className="px-3 py-1.5 rounded-full bg-white/5 border border-white/10 text-xs text-white/80">
                      {selected.source}
                    </span>
                  </div>
  
                  <p className="text-sm text-white/70 leading-relaxed">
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
                </motion.div>
              </AnimatePresence>
            </div>
          </div>
        </div>
  
        <SourceLogoStrip />
      </motion.section>
    );
  }
      