export default function Documentation() {
    return (
      <section className="pt-32 pb-24 px-6 md:px-12 max-w-6xl mx-auto">
        
        {/* HEADER */}
        <header className="mb-16">
          <h1 className="text-4xl md:text-5xl font-bold tracking-tight">
            TaazaKhabar API Documentation
          </h1>
          <p className="mt-4 text-lg text-black/70 max-w-3xl">
            Access real-time narrative detection, topic clustering, and
            intelligence signals built for analysts, researchers, and AI systems.
          </p>
        </header>
  
        {/* SECTION */}
        <div className="space-y-16">
  
          {/* AUTH */}
          <section>
            <h2 className="text-2xl font-semibold mb-3">Authentication</h2>
            <p className="text-black/70 mb-4 max-w-2xl">
              All API requests require a valid API key passed via the Authorization
              header.
            </p>
            <pre className="bg-black text-white rounded-xl p-6 text-sm overflow-x-auto">
  {`Authorization: Bearer YOUR_API_KEY`}
            </pre>
          </section>
  
          {/* ENDPOINT */}
          <section>
            <h2 className="text-2xl font-semibold mb-3">Detect Narratives</h2>
            <p className="text-black/70 mb-4 max-w-2xl">
              Analyze raw text or articles to detect emerging narratives and
              cluster them by topic.
            </p>
            <pre className="bg-black text-white rounded-xl p-6 text-sm">
  {`POST /v1/narratives/detect`}
            </pre>
          </section>
  
          {/* RESPONSE */}
          <section>
            <h2 className="text-2xl font-semibold mb-3">Response Format</h2>
            <pre className="bg-black text-white rounded-xl p-6 text-sm">
  {`{
    "topic": "Geopolitical Tensions",
    "confidence": 0.87,
    "signals": ["sudden_volume_spike", "cross-source repetition"]
  }`}
            </pre>
          </section>
  
        </div>
      </section>
    );
  }
  