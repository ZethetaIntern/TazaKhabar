import { motion, useScroll, useTransform, useSpring } from "motion/react";
import { useEffect, useRef, useState } from "react";
import BlurText from "./BlurText";
import { supabase } from "../lib/supabase";

export default function NewsDashboardWindow() {
  const ref = useRef(null);

  const [news, setNews] = useState([]);
  const [selected, setSelected] = useState(null);
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(true);

  /* ======================
     FETCH FROM SUPABASE
  ====================== */
  useEffect(() => {
    const fetchNews = async () => {
      /* STEP 1: Emerging titles */
      const { data: emerging, error } = await supabase
        .from("emerging_news")
        .select("title, topic_id, power_score, emergence_flag")
        .in("emergence_flag", ["viral_emerging", "emerging"])
        .order("power_score", { ascending: false })
        .limit(30);
  
      if (error) {
        console.error("Emerging fetch error", error);
        return;
      }
  
      const titles = emerging.map(e => e.title);
  
      /* STEP 2: Article text */
      const { data: articles, error: articleError } = await supabase
        .from("news_articles")
        .select("title, text")
        .in("title", titles);
  
      if (articleError) {
        console.error("Article fetch error", articleError);
        return;
      }
  
      /* STEP 3: Merge */
      const formatted = emerging.map(item => {
        const article = articles.find(a => a.title === item.title);
  
        return {
          id: item.title,
          title: item.title,
          summary: article
            ? article.text.slice(0, 350) + "..."
            : "Article text not available",
          categories: [
            `Topic ${item.topic_id}`,
            item.emergence_flag
          ],
          fullText: article?.text || ""
        };
      });
  
      setNews(formatted);
      setSelected(formatted[0]);
      setLoading(false);
    };
  
    fetchNews();
  }, []);
  

  /* ======================
     SCROLL ANIMATION
  ====================== */
  const { scrollYProgress } = useScroll({
    target: ref,
    offset: ["start 80%", "start 30%"]
  });

  const rawScale = useTransform(scrollYProgress, [0, 1], [0.75, 0.96]);
  const scale = useSpring(rawScale, {
    stiffness: 120,
    damping: 26,
    mass: 0.9
  });

  const rawY = useTransform(scrollYProgress, [0, 1], [120, 0]);
  const y = useSpring(rawY, {
    stiffness: 120,
    damping: 28
  });

  /* ======================
     FILTER
  ====================== */
  const filteredNews = news.filter(n =>
    n.title.toLowerCase().includes(query.toLowerCase())
  );

  /* ======================
     LOADING STATE
  ====================== */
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
      className="
        relative mx-auto
        mt-32 mb-64
        w-[96%] max-w-[92rem]
        rounded-[38px]
        overflow-hidden
        will-change-transform
      "
    >
      {/* ⭐ BORDER */}
      <div className="absolute inset-0 rounded-[38px] p-[2px]">
        <div className="
          absolute inset-0 rounded-[38px]
          bg-[conic-gradient(from_180deg_at_50%_50%,
            rgba(99,102,241,0.9),
            rgba(56,189,248,0.85),
            rgba(236,72,153,0.9),
            rgba(99,102,241,0.9)
          )]
          animate-spin-slow
        " />
        <div className="absolute inset-[2px] rounded-[36px] bg-black" />
      </div>

      {/* CONTENT */}
      <div className="relative z-10 bg-black rounded-[36px]">

        {/* HEADER */}
        <div className="px-16 py-12 border-b border-white/10">
          <BlurText
            text="News Intelligence"
            animateBy="words"
            direction="top"
            delay={60}
            className="text-3xl font-semibold text-white"
          />

          <p className="text-sm text-white/50 mt-3">
            Emerging narratives extracted from global news
          </p>

          <input
            value={query}
            onChange={e => setQuery(e.target.value)}
            placeholder="Search emerging news…"
            className="
              mt-6 w-full max-w-xl
              rounded-xl bg-white/5
              border border-white/10
              px-5 py-3 text-sm text-white
              placeholder:text-white/40
              focus:outline-none focus:border-white/30
            "
          />
        </div>

        {/* BODY */}
        <div className="grid xl:grid-cols-3 gap-14 px-16 py-14">

          {/* LEFT LIST */}
          <div className="space-y-4">
            {filteredNews.map(item => (
              <button
                key={item.id}
                onClick={() => setSelected(item)}
                className={`
                  w-full text-left rounded-2xl px-6 py-5
                  border transition-all
                  ${
                    selected.id === item.id
                      ? "bg-white/10 border-white/30 scale-[1.02]"
                      : "bg-white/5 border-white/10 hover:bg-white/10"
                  }
                `}
              >
                <p className="text-sm text-white font-medium">
                  {item.title}
                </p>
              </button>
            ))}
          </div>

          {/* RIGHT DETAILS */}
          <div className="xl:col-span-2 space-y-8">
            <BlurText
              key={selected.title}
              text={selected.title}
              animateBy="words"
              direction="top"
              delay={50}
              className="text-2xl font-semibold text-white"
            />

            <p className="text-white/60 max-w-2xl">
              {selected.summary}
            </p>

            <div className="flex flex-wrap gap-3">
              {selected.categories.map(cat => (
                <span
                  key={cat}
                  className="
                    px-4 py-2 rounded-full
                    bg-white/5 border border-white/10
                    text-xs text-white/70
                  "
                >
                  {cat}
                </span>
              ))}
            </div>
          </div>

        </div>
      </div>
    </motion.section>
  );
}
    