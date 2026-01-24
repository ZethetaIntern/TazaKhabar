import { useEffect, useState } from "react";

const API_KEY = import.meta.env.VITE_NEWSDATA_API_KEY;

export default function useNews(query = "silver OR silver market OR precious metals") {
  const [articles, setArticles] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    setLoading(true);

    fetch(
      `https://newsapi.org/v2/everything?q=${query}&language=en&pageSize=12&sortBy=publishedAt&apiKey=${API_KEY}`
    )
      .then(res => res.json())
      .then(data => {
        if (data.status !== "ok") {
          throw new Error(data.message);
        }
        setArticles(data.articles);
        setLoading(false);
      })
      .catch(err => {
        setError(err.message);
        setLoading(false);
      });
  }, [query]);

  return { articles, loading, error };
}
