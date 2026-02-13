# Nimbus Weather Model API - Documentation Index

## Quick Navigation

Choose the documentation that best fits your needs:

### 👤 For Human Users

**[Human User Guide](HUMAN_USER_GUIDE.md)** - If you're a developer, researcher, or weather enthusiast

Read this if you want to:
- Learn how to use the API directly
- Understand meteorological concepts
- See practical examples and workflows
- Get weather data for your application
- Explore forecast models and their capabilities

**What's inside:**
- Getting started tutorial
- API endpoint reference with examples
- Meteorological parameter explanations
- Common use case workflows (storm chasing, winter weather, etc.)
- Troubleshooting guide

---

### 🤖 For AI Agents

**[AI Agent Usage Guide](AI_AGENT_USAGE_GUIDE.md)** - If you're building or configuring an AI weather agent

Read this if you want to:
- Integrate this API with OpenClaw or similar agents
- Optimize agent decision-making logic
- Implement efficient weather scanning workflows
- Communicate weather information to users automatically
- Handle errors and edge cases in agent code

**What's inside:**
- Recommended agent workflow (scan → prioritize → analyze → communicate)
- Complete code examples with decision trees
- Communication templates for alerts and summaries
- Performance optimization techniques
- Error handling strategies

---

## Additional Documentation

### Technical Deep-Dives

- **[Meteorological Enhancements](METEOROLOGICAL_ENHANCEMENTS.md)**
  - Detailed explanation of severe weather parameters (STP, SCP, EHI)
  - Hodograph analysis and storm motion vectors
  - Ensemble statistics and spread interpretation
  - Comparison to tools like SounderPy

- **[Interesting Weather Finder Summary](INTERESTING_WEATHER_FINDER_SUMMARY.md)**
  - Technical implementation details of `/scan/synoptic-patterns`
  - Design decisions and architecture
  - Response structure evolution
  - Testing coverage

- **[Workflow Diagrams](WORKFLOW_DIAGRAMS.md)**
  - Visual ASCII diagrams of API workflows
  - Data flow architecture
  - Parallel processing examples
  - Decision trees for different scenarios

### API Reference

- **OpenAPI Specification**: `GET /openapi.yaml` - Complete API specification
- **Agent Manifest**: `GET /agent-manifest` - Agent-specific metadata

---

## Quick Start (Everyone)

```bash
# Install dependencies
pip install -r requirements.txt

# Run the API
uvicorn app.main:app --reload

# Test it works
curl "http://localhost:8000/forecast/point?lat=40.0&lon=-105.0"
```

---

## Documentation Philosophy

This API is designed with **AI agents as the primary users**, but that doesn't mean humans are left out:

### For Humans
- **Clear endpoint documentation** with examples
- **Meteorological concepts explained** in accessible terms
- **Practical workflows** for common scenarios
- **Troubleshooting guides** when things go wrong

### For AI Agents
- **Structured JSON responses** optimized for parsing
- **Interest-driven scanning** to find relevant weather automatically  
- **Progressive detail retrieval** to minimize unnecessary queries
- **Comprehensive grounding** for data provenance and transparency

Both audiences benefit from well-designed APIs and complete documentation!

---

## Contributing to Documentation

Documentation improvements are welcome! Consider:

- **Clarifying confusing sections** - If something wasn't clear, it probably confused others too
- **Adding examples** - Real-world use cases help everyone
- **Fixing errors** - Typos, outdated info, broken links
- **Expanding coverage** - New features need new docs

---

## Document Versioning

| Document | Last Updated | Version |
|----------|--------------|---------|
| Human User Guide | 2026-02-10 | 1.0 |
| AI Agent Usage Guide | 2026-02-10 | 1.0 |
| Meteorological Enhancements | 2026-02-10 | 1.0 |
| Workflow Diagrams | 2026-02-10 | 1.0 |

---

## Need Help?

- **Humans**: Start with the [Human User Guide](HUMAN_USER_GUIDE.md)
- **AI Developers**: Start with the [AI Agent Usage Guide](AI_AGENT_USAGE_GUIDE.md)
- **Quick Reference**: Check the [README](../README.md)
- **API Exploration**: Try the [OpenAPI docs](http://localhost:8000/docs) when server is running
