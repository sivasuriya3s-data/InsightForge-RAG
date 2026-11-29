# Agent graph

```mermaid
---
config:
  flowchart:
    curve: linear
---
graph TD;
	__start__([<p>__start__</p>]):::first
	router(router)
	rewriter(rewriter)
	retriever(retriever)
	grader(grader)
	bump_retry(bump_retry)
	web_search(web_search)
	writer(writer)
	critic(critic)
	refuse(refuse)
	sql_agent(sql_agent)
	approval(approval)
	__end__([<p>__end__</p>]):::last
	__start__ --> router;
	approval -. &nbsp;done&nbsp; .-> __end__;
	approval -.-> writer;
	bump_retry --> rewriter;
	critic -. &nbsp;done&nbsp; .-> approval;
	critic -.-> writer;
	grader -.-> bump_retry;
	grader -.-> web_search;
	grader -.-> writer;
	retriever --> grader;
	rewriter --> retriever;
	router -.-> refuse;
	router -.-> rewriter;
	router -.-> sql_agent;
	sql_agent -.-> rewriter;
	sql_agent -.-> writer;
	web_search --> writer;
	writer --> critic;
	refuse --> __end__;
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc

```
