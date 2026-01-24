import React from "react";

const DiagonalMarquees = ({
  textA = "FIRE SAFETY  •  FIRE AUDIT  •  FIRE NOC  •  COMPLIANCE  •  LIFE SAFETY  • ",
  textB = "SPRINKLER SYSTEMS  •  HYDRANT SYSTEMS  •  FIRE EXTINGUISHERS  •  TRAINING & MOCK DRILLS  • ",
  speedA = 20,
  speedB = 16
}) => {
  const repeatedA = textA.repeat(12);
  const repeatedB = textB.repeat(12);

  return (
    <>
      {/* 🔶 DIAGONAL MARQUEES */}
      <div
        className="
          absolute left-0 top-[72px]
          w-full h-0 overflow-visible
          pointer-events-none z-40
        "
        aria-hidden="true"
      >
        {/* STRIP A */}
        <div
          className="
            absolute left-[-14vw] w-[128vw]
            flex items-center
            translate-y-[-52px] -rotate-[7deg]
            z-[31]
          "
        >
          <div className="w-full overflow-hidden rounded-md bg-yellow-400 shadow-lg">
            <div
              className="flex whitespace-nowrap w-[200%] animate-marquee-left"
              style={{ animationDuration: `${speedA}s` }}
            >
              <span className="marquee-text">{repeatedA}</span>
              <span className="marquee-text">{repeatedA}</span>
            </div>
          </div>
        </div>

        {/* STRIP B */}
        <div
          className="
            absolute left-[-14vw] w-[128vw]
            flex items-center
            translate-y-[-8px] rotate-[7deg]
            z-[29]
          "
        >
          <div className="w-full overflow-hidden rounded-md bg-yellow-400 shadow-lg">
            <div
              className="flex whitespace-nowrap w-[200%] animate-marquee-right"
              style={{ animationDuration: `${speedB}s` }}
            >
              <span className="marquee-text">{repeatedB}</span>
              <span className="marquee-text">{repeatedB}</span>
            </div>
          </div>
        </div>
      </div>

      {/* 🎞️ INTERNAL STYLES (NO CSS FILE NEEDED) */}
      <style jsx>{`
        .marquee-text {
          display: inline-flex;
          align-items: center;
          padding: 6px 14px;
          font-size: 12px;
          font-weight: 800;
          text-transform: uppercase;
          letter-spacing: 1px;
          color: #111;
        }

        .marquee-text::after {
          content: "●";
          margin-left: 8px;
          opacity: 0.6;
        }

        @keyframes marquee-left {
          from {
            transform: translateX(0);
          }
          to {
            transform: translateX(-50%);
          }
        }

        @keyframes marquee-right {
          from {
            transform: translateX(-50%);
          }
          to {
            transform: translateX(0);
          }
        }

        .animate-marquee-left {
          animation-name: marquee-left;
          animation-timing-function: linear;
          animation-iteration-count: infinite;
        }

        .animate-marquee-right {
          animation-name: marquee-right;
          animation-timing-function: linear;
          animation-iteration-count: infinite;
        }
      `}</style>
    </>
  );
};

export default DiagonalMarquees;
