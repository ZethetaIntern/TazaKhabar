export default function MCPServerGuide() {
    return (
      <section className="pt-32 pb-24 px-6 md:px-12 max-w-6xl mx-auto">
  
        {/* HEADER */}
        <header className="mb-16">
          <h1 className="text-4xl md:text-5xl font-bold tracking-tight">
            MCP Server Guide
          </h1>
          <p className="mt-4 text-lg text-black/70 max-w-3xl">
            The Model Context Protocol (MCP) Server enables TaazaKhabar to expose
            narratives, signals, and intelligence streams to AI agents, dashboards,
            and external systems in a standardized way.
          </p>
        </header>
  
        {/* CONTENT */}
        <div className="space-y-16">
  
          {/* WHAT IS MCP */}
          <section>
            <h2 className="text-2xl font-semibold mb-3">What is MCP?</h2>
            <p className="text-black/70 max-w-3xl leading-relaxed">
              MCP (Model Context Protocol) defines how AI models interact with
              external tools, memory, and live data sources. The TaazaKhabar MCP
              Server acts as a bridge between narrative intelligence and AI systems,
              allowing agents to query emerging topics, retrieve context, and
              reason over real-time signals.
            </p>
          </section>
  
          {/* ARCHITECTURE */}
          <section>
            <h2 className="text-2xl font-semibold mb-3">High-Level Architecture</h2>
            <p className="text-black/70 max-w-3xl mb-4">
              The MCP Server sits between TaazaKhabar’s backend intelligence
              pipeline and consuming AI agents or applications.
            </p>
  
            <ul className="list-disc list-inside text-black/70 space-y-2">
              <li>TaazaKhabar Narrative Engine (topics, signals, metadata)</li>
              <li>MCP Server (protocol + tool interface)</li>
              <li>AI Agents / Dashboards / External Systems</li>
            </ul>
          </section>
  
          {/* INSTALLATION */}
          <section>
            <h2 className="text-2xl font-semibold mb-3">Installation</h2>
            <p className="text-black/70 mb-4 max-w-3xl">
              Install the MCP server package using npm. Node.js 18+ is recommended.
            </p>
  
            <pre className="bg-black text-white rounded-xl p-6 text-sm overflow-x-auto">
  {`npm install @taazakhabar/mcp-server`}
            </pre>
          </section>
  
          {/* RUNNING */}
          <section>
            <h2 className="text-2xl font-semibold mb-3">Running the MCP Server</h2>
            <p className="text-black/70 mb-4 max-w-3xl">
              Once installed, start the MCP server using the provided CLI command.
            </p>
  
            <pre className="bg-black text-white rounded-xl p-6 text-sm overflow-x-auto">
  {`npm run mcp:start`}
            </pre>
          </section>
  
          {/* CONFIG */}
          <section>
            <h2 className="text-2xl font-semibold mb-3">Configuration</h2>
            <p className="text-black/70 mb-4 max-w-3xl">
              The MCP server can be configured using environment variables to
              control authentication, data access, and runtime behavior.
            </p>
  
            <pre className="bg-black text-white rounded-xl p-6 text-sm overflow-x-auto">
  {`TAAZAKHABAR_API_KEY=your_api_key_here
  MCP_PORT=3333
  MCP_LOG_LEVEL=info`}
            </pre>
          </section>
  
          {/* USE CASES */}
          <section>
            <h2 className="text-2xl font-semibold mb-3">Common Use Cases</h2>
  
            <ul className="list-disc list-inside text-black/70 space-y-2 max-w-3xl">
              <li>AI agents querying emerging narratives in real time</li>
              <li>Dashboards visualizing topic evolution and signals</li>
              <li>Research tools consuming structured narrative context</li>
              <li>Automated alerting and decision-support systems</li>
            </ul>
          </section>
  
          {/* NEXT STEPS */}
          <section>
            <h2 className="text-2xl font-semibold mb-3">Next Steps</h2>
            <p className="text-black/70 max-w-3xl">
              Explore the API documentation to understand available tools and
              endpoints, or integrate the MCP server directly with your AI agents
              to start consuming live narrative intelligence.
            </p>
          </section>
  
        </div>
      </section>
    );
  }
  