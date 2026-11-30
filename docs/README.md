# Design docs

## Decision records

[`decisions/`](decisions/) contains Architecture Decision Records for choices that shape the current code:

- [ADR-001](decisions/ADR-001.md): local LLM inference via Ollama behind a pluggable provider
- [ADR-002](decisions/ADR-002.md): local hash embeddings and an in-memory vector store

## Vision diagrams

The numbered folders (`00_Vision` … `11_Research`) contain [Mermaid](https://mermaid.js.org/) diagrams (`.mmd`) of the **full platform vision**. They were written before implementation, and **much of what they describe is not built**. That includes custom LLM pretraining, fine-tuning and quantization (`04_LLM`, `09_Training`), code-review and bug-detection pipelines (`05_Code_Intelligence`), authentication and websockets (`07_API`), and production infrastructure (`10_Infrastructure`).

For what actually exists today, see the [README](../README.md).

To view a diagram, paste it into [mermaid.live](https://mermaid.live) or use an editor with a Mermaid extension. Some diagrams use the `elk` layout, which mermaid.live supports.
