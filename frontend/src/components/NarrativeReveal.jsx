import React from "react";
import ScrollReveal from "./ScrollReveal";

export default function NarrativeReveal() {
  return (
    <section className="relative bg-white pt-12 pb-32 px-6 md:px-16 -mt-24">
      <div className="max-w-6xl mx-auto">

        <ScrollReveal
          enableBlur
          blurStrength={6}
          textClassName="text-slate-900"
        >
          <>
            It begins by <span className="text-indigo-600">listening</span> not to
            keywords, but to <span className="text-indigo-600">patterns</span>.
            <br />
            <span className="text-emerald-600">Signals</span> emerge where others see noise.
            <br />
            <span className="text-violet-600">Narratives</span> form, evolve, collide, and dissolve.
            <br />
            This is where <span className="text-rose-600">intelligence</span> becomes{" "}
            <span className="text-rose-600">architecture</span>.
          </>
        </ScrollReveal>

        <p className="mt-24 text-lg md:text-xl tracking-[0.25em] uppercase text-slate-500 text-center font-medium">
          System Architecture ↓
        </p>

      </div>
    </section>
  );
}
