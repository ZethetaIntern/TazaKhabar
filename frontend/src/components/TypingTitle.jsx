import { useTypewriter, Cursor } from "react-simple-typewriter";

export default function TypingTitle() {
  const [text] = useTypewriter({
    words: [
      "Breaking News. Reimagined.",
      "ताज़ा खबरें, सबसे पहले",
      "नवीन बातम्या, विश्वासार्ह",
      "تازہ خبریں، فوری",
    ],
    loop: true,
    delaySpeed: 2000,
    typeSpeed: 60,
    deleteSpeed: 40,
  });

  return (
    <h2 className="text-lg md:text-2xl font-medium">
      <span className="bg-gradient-to-r from-indigo-500 via-purple-500 to-pink-500 bg-clip-text text-transparent">
        {text}
      </span>
      <Cursor cursorStyle="|" cursorColor="#6366f1" />
    </h2>
  );
}
