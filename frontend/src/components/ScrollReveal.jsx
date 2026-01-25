import { useEffect, useRef } from "react";
import { gsap } from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";

gsap.registerPlugin(ScrollTrigger);

const ScrollReveal = ({
  children,
  scrollContainerRef,
  enableBlur = true,
  baseOpacity = 0.05,
  baseRotation = 2,
  blurStrength = 6,
  containerClassName = "",
  textClassName = "",
}) => {
  const containerRef = useRef(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    /* ===============================
       WRAP ALL WORDS (TEXT + JSX)
    =============================== */
    const wrapWords = (node) => {
      if (node.nodeType === Node.TEXT_NODE) {
        return node.textContent.split(/(\s+)/).map((word) => {
          if (word.trim() === "") return document.createTextNode(word);
          const span = document.createElement("span");
          span.className = "word inline-block";
          span.textContent = word;
          return span;
        });
      }

      if (node.nodeType === Node.ELEMENT_NODE) {
        const clone = node.cloneNode(false);
        node.childNodes.forEach((child) => {
          wrapWords(child).forEach((n) => clone.appendChild(n));
        });
        return [clone];
      }

      return [];
    };

    const originalNodes = Array.from(el.childNodes);
    el.innerHTML = "";
    originalNodes.forEach((node) => {
      wrapWords(node).forEach((n) => el.appendChild(n));
    });

    const scroller = scrollContainerRef?.current || window;
    const words = el.querySelectorAll(".word");

    /* ===============================
       CONTAINER ROTATION (subtle)
    =============================== */
    gsap.fromTo(
      el,
      { transformOrigin: "0% 50%", rotate: baseRotation },
      {
        rotate: 0,
        ease: "none",
        scrollTrigger: {
          trigger: el,
          scroller,
          start: "top bottom",
          end: "bottom 65%",
          scrub: true,
        },
      }
    );

    /* ===============================
       OPACITY REVEAL (slow)
    =============================== */
    gsap.fromTo(
      words,
      { opacity: baseOpacity },
      {
        opacity: 1,
        stagger: 0.08,
        ease: "none",
        scrollTrigger: {
          trigger: el,
          scroller,
          start: "top bottom",
          end: "bottom 65%",
          scrub: true,
        },
      }
    );

    /* ===============================
       BLUR REVEAL (slow)
    =============================== */
    if (enableBlur) {
      gsap.fromTo(
        words,
        { filter: `blur(${blurStrength}px)` },
        {
          filter: "blur(0px)",
          stagger: 0.08,
          ease: "none",
          scrollTrigger: {
            trigger: el,
            scroller,
            start: "top bottom",
            end: "bottom 65%",
            scrub: true,
          },
        }
      );
    }

    return () => ScrollTrigger.getAll().forEach((t) => t.kill());
  }, [scrollContainerRef, enableBlur, baseOpacity, baseRotation, blurStrength]);

  return (
    <h2 ref={containerRef} className={containerClassName}>
      <p
        className={`text-[clamp(1.6rem,4vw,3rem)] leading-[1.25] font-semibold whitespace-pre-line ${textClassName}`}
      >
        {children}
      </p>
    </h2>
  );
};

export default ScrollReveal;
