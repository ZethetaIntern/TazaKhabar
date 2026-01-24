import LogoLoop from "./LogoLoop";
import { sourceLogos } from "../data/sourceLogos";
import BlurText from "./BlurText";

export default function SourceLogoStrip() {
  return (
    <section className="relative mt-36">
      {/* CENTER HEADING */}
      <div className="mb-16 flex justify-center">
        <BlurText
          text="DATA SOURCES POWERING OUR INTELLIGENCE"
          animateBy="words"
          direction="top"
          delay={60}
          className="
            text-center
            text-3xl
            md:text-2xl
            lg:text-3xl
            font-extrabold
            tracking-wide
            text-black
            max-w-4xl
          "
        />
      </div>

      {/* LOGO LOOP */}
      <LogoLoop
        logos={sourceLogos}
        speed={90}
        direction="left"
        logoHeight={35}
        gap={48}
        pauseOnHover={true}
        scaleOnHover={true}
        fadeOut={true}
        fadeOutColor="#ffffff"
        ariaLabel="News data sources"
        className="mx-auto max-w-6xl"
      />
    </section>
  );
}
