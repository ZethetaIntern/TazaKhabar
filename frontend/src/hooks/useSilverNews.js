import { useEffect, useState } from "react";

const API_KEY = import.meta.env.VITE_NEWSDATA_API_KEY;

export default function useSilverNews() {
  const [articles, setArticles] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    const fetchNews = async () => {
      try {
        setLoading(true);

        const url = `https://newsdata.io/api/1/news?apikey=${API_KEY}&q=silver%20OR%20silver%20market%20OR%20precious%20metals&language=en&category=business`;

        const res = await fetch(url);
        const data = await res.json();

        if (data.status !== "success") {
          throw new Error("Failed to fetch silver news");
        }

        setArticles(data.results);
      } catch (err) {
        setError(err.message);
      } finally {
        setLoading(false);
      }
    };

    fetchNews();
  }, []);

  return { articles, loading, error };
}
