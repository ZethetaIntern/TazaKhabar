import useNews from "./useNews";
import NewsCarousel from "./NewsCarousel";

export default function NewsSection() {
  const { articles, loading, error } = useNews("artificial intelligence");

  return (
    <section
      id="news"
      className="relative w-full py-24 bg-white"
    >
      {/* Heading */}
      <div className="mb-12 px-6 max-w-6xl mx-auto">
        <h2 className="text-4xl font-bold">
          Today’s Signals
        </h2>
        <p className="mt-2 text-black/60">
          Stories shaping the narrative right now
        </p>
      </div>

      {/* States */}
      {loading && (
        <p className="px-6 text-black/50">Loading news…</p>
      )}

      {error && (
        <p className="px-6 text-red-500">Error: {error}</p>
      )}

      {!loading && !error && (
        <NewsCarousel articles={articles} />
      )}
    </section>
  );
}
