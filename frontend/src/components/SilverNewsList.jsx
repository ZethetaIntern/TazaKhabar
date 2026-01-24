import useSilverNews from "../hooks/useSilverNews";

export default function SilverNewsList() {
  const { articles, loading, error } = useSilverNews();

  if (loading) return <p className="text-center">Loading silver market news…</p>;
  if (error) return <p className="text-red-500">{error}</p>;

  return (
    <div className="max-w-5xl mx-auto py-12 space-y-6">
      {articles.map((news, i) => (
        <article
          key={i}
          className="p-6 rounded-xl border border-black/10 bg-white shadow-sm"
        >
          <h2 className="text-xl font-semibold">{news.title}</h2>
          <p className="mt-2 text-black/70">{news.description}</p>

          <div className="mt-3 flex items-center justify-between text-sm text-black/50">
            <span>{news.source_id}</span>
            <a
              href={news.link}
              target="_blank"
              rel="noreferrer"
              className="underline"
            >
              Read more
            </a>
          </div>
        </article>
      ))}
    </div>
  );
}
