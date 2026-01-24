import { motion } from "motion/react";

const headlines = [
  "Silver prices surge amid global uncertainty",
  "Silver ETF inflows hit yearly high",
  "Precious metals outperform equities",
  "Industrial demand boosts silver outlook",
  "Commodities rally led by metals",
  "Investors hedge inflation with silver"
];

export default function HorizontalNewsCarousel({
  direction = "rtl",
  speed = 90
}) {
  const items = [...headlines, ...headlines];

  return (
    <div className="relative w-full overflow-hidden py-2">
      {/* gradient edge fade */}
      <div className="pointer-events-none absolute inset-y-0 left-0 w-24 bg-gradient-to-r from-white to-transparent z-10" />
      <div className="pointer-events-none absolute inset-y-0 right-0 w-24 bg-gradient-to-l from-white to-transparent z-10" />

      <motion.div
        className="flex gap-8 whitespace-nowrap"
        initial={{ x: direction === "rtl" ? 0 : "-50%" }}
        animate={{ x: direction === "rtl" ? "-50%" : 0 }}
        transition={{
          repeat: Infinity,
          duration: speed,
          ease: "linear"
        }}
      >
        {items.map((title, i) => (
          <motion.div
            key={i}
            whileHover={{
              y: -6,
              scale: 1.03
            }}
            transition={{ type: "spring", stiffness: 300, damping: 20 }}
            className="
              group relative
              px-7 py-4
              rounded-2xl
              bg-white/60 backdrop-blur-xl
              border border-black/10
              shadow-[0_10px_30px_rgba(0,0,0,0.12)]
              cursor-default
            "
          >
            {/* animated gradient ring */}
            <span
              className="
                absolute inset-0 rounded-2xl
                bg-gradient-to-r from-zinc-300/0 via-zinc-400/40 to-zinc-300/0
                opacity-0 group-hover:opacity-100
                transition-opacity
                pointer-events-none
              "
            />

            {/* glow */}
            <span
              className="
                absolute -inset-1 rounded-2xl
                bg-gradient-to-r from-zinc-400/20 to-zinc-200/20
                blur-xl opacity-0 group-hover:opacity-100
                transition-opacity
                pointer-events-none
              "
            />

            {/* content */}
            <div className="relative z-10 flex items-center gap-3">
              <span className="text-xs font-bold tracking-widest text-black/40">
                ●
              </span>
              <span className="text-sm font-semibold tracking-wide text-black">
                {title}
              </span>
            </div>
          </motion.div>
        ))}
      </motion.div>
    </div>
  );
  
}
