```mermaid
flowchart TD
    A[Start<br/>Input: User Query<br/>thread_id] --> B[Retrieve Long-term<br/>InMemoryStore/Redis<br/>RAG: top-3 relevantes<br/>namespace='user_finance']
    B --> C[Inject Context<br/>+ System Prompt<br/>Short-term: Carrega histórico<br/>MemorySaver]
    C --> D[Filter/Trim Short-term<br/>trim_messages(4k tokens)<br/>Summary antigo<br/>Prioriza human/tool]
    D --> E[LLM Agent<br/>ChatOpenAI/grok<br/>+ MCP Tools<br/>PostgreSQL queries]
    E --> F[Extract Facts<br/>Summarize response<br/>Update Long-term Store<br/>key='session_facts']
    F --> G[Persist State<br/>Checkpointer: MemorySaver<br/>Próximo passo ou END]
    G -.->|Nova query| A
    
    style A fill:#e1f5fe
    style B fill:#f3e5f5
    style C fill:#fff3e0
    style D fill:#e8f5e8
    style E fill:#fce4ec
    style F fill:#f3e5f5
    style G fill:#e0f2f1
```



comandos 

uv run -m src.main
uv run streamlit run streamlit_chat_app.py


✓ 1 tools obtidas
Tools: ['query']...

✓ Grafo compilado

{'messages': [HumanMessage(content='Quais são as minhas tabelas?', additional_kwargs={}, response_metadata={}, id='ef1ba274-04e6-4af7-afa0-105f89404d6f'), AIMessage(content='', additional_kwargs={'refusal': None}, response_metadata={'token_usage': {'completion_tokens': 26, 'prompt_tokens': 270, 'total_tokens': 296, 'completion_tokens_details': {'accepted_prediction_tokens': 0, 'audio_tokens': 0, 'reasoning_tokens': 0, 'rejected_prediction_tokens': 0}, 'prompt_tokens_details': {'audio_tokens': 0, 'cached_tokens': 0}}, 'model_provider': 'openai', 'model_name': 'gpt-4o-mini-2024-07-18', 'system_fingerprint': 'fp_1590f93f9d', 'id': 'chatcmpl-D5aOHhOAWSO8KMsihKMI7DF9Jsg9j', 'service_tier': 'default', 'finish_reason': 'tool_calls', 'logprobs': None}, id='lc_run--019c2991-0370-70b2-8080-735cef50de71-0', tool_calls=[{'name': 'query', 'args': {'sql': "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public';"}, 'id': 'call_aDBnqdcR3bsDCo4va9UoKS3t', 'type': 'tool_call'}], invalid_tool_calls=[], usage_metadata={'input_tokens': 270, 'output_tokens': 26, 'total_tokens': 296, 'input_token_details': {'audio': 0, 'cache_read': 0}, 'output_token_details': {'audio': 0, 'reasoning': 0}}), ToolMessage(content=[{'type': 'text', 'text': '[
  {
    "table_name": "_prisma_migrations"
  },
  {
    "table_name": "Account"
  },
  {
    "table_name": "observations"
  },
  {
    "table_name": "Session"
  },
  {
    "table_name": "traces"
  },
  {
    "table_name": "verification_tokens"
  },
  {
    "table_name": "scores"
  },
  {
    "table_name": "users"
  },
  {
    "table_name": "api_keys"
  },
  {
    "table_name": "projects"
  },
  {
    "table_name": "project_memberships"
  },
  {
    "table_name": "cron_jobs"
  },
  {
    "table_name": "dataset_items"
  },
  {
    "table_name": "dataset_run_items"
  },
  {
    "table_name": "dataset_runs"
  },
  {
    "table_name": "datasets"
  },
  {
    "table_name": "prompts"
  },
  {
    "table_name": "trace_sessions"
  },
  {
    "table_name": "membership_invitations"
  },
  {
    "table_name": "models"
  },
  {
    "table_name": "audit_logs"
  },
  {
    "table_name": "sso_configs"
  },
  {
    "table_name": "posthog_integrations"
  },
  {
    "table_name": "llm_api_keys"
  },
  {
    "table_name": "job_configurations"
  },
  {
    "table_name": "eval_templates"
  },
  {
    "table_name": "job_executions"
  },
  {
    "table_name": "score_configs"
  },
  {
    "table_name": "batch_exports"
  },
  {
    "table_name": "organization_memberships"
  },
  {
    "table_name": "comments"
  },
  {
    "table_name": "organizations"
  },
  {
    "table_name": "annotation_queues"
  },
  {
    "table_name": "annotation_queue_items"
  },
  {
    "table_name": "background_migrations"
  },
  {
    "table_name": "prices"
  },
  {
    "table_name": "media"
  },
  {
    "table_name": "trace_media"
  },
  {
    "table_name": "observation_media"
  },
  {
    "table_name": "billing_meter_backups"
  },
  {
    "table_name": "prompt_dependencies"
  },
  {
    "table_name": "llm_schemas"
  },
  {
    "table_name": "llm_tools"
  },
  {
    "table_name": "prompt_protected_labels"
  },
  {
    "table_name": "blob_storage_integrations"
  },
  {
    "table_name": "dashboard_widgets"
  },
  {
    "table_name": "dashboards"
  },
  {
    "table_name": "table_view_presets"
  },
  {
    "table_name": "default_llm_models"
  },
  {
    "table_name": "actions"
  },
  {
    "table_name": "triggers"
  },
  {
    "table_name": "automations"
  },
  {
    "table_name": "automation_executions"
  },
  {
    "table_name": "slack_integrations"
  },
  {
    "table_name": "pending_deletions"
  },
  {
    "table_name": "annotation_queue_assignments"
  },
  {
    "table_name": "surveys"
  },
  {
    "table_name": "mixpanel_integrations"
  },
  {
    "table_name": "cloud_spend_alerts"
  },
  {
    "table_name": "notification_preferences"
  },
  {
    "table_name": "comment_reactions"
  },
  {
    "table_name": "pricing_tiers"
  },
  {
    "table_name": "batch_actions"
  }
]', 'id': 'lc_f75352e9-d707-4080-8d50-03590042c3b4'}], name='query', id='5d055e27-7760-47d1-bdfa-2154c1a17902', tool_call_id='call_aDBnqdcR3bsDCo4va9UoKS3t'), AIMessage(content='As suas tabelas são:

1. _prisma_migrations
2. Account
3. observations
4. Session
5. traces
6. verification_tokens
7. scores
8. users
9. api_keys
10. projects
11. project_memberships
12. cron_jobs
13. dataset_items
14. dataset_run_items
15. dataset_runs
16. datasets
17. prompts
18. trace_sessions
19. membership_invitations
20. models
21. audit_logs
22. sso_configs
23. posthog_integrations
24. llm_api_keys
25. job_configurations
26. eval_templates
27. job_executions
28. score_configs
29. batch_exports
30. organization_memberships
31. comments
32. organizations
33. annotation_queues
34. annotation_queue_items
35. background_migrations
36. prices
37. media
38. trace_media
39. observation_media
40. billing_meter_backups
41. prompt_dependencies
42. llm_schemas
43. llm_tools
44. prompt_protected_labels
45. blob_storage_integrations
46. dashboard_widgets
47. dashboards
48. table_view_presets
49. default_llm_models
50. actions
51. triggers
52. automations
53. automation_executions
54. slack_integrations
55. pending_deletions
56. annotation_queue_assignments
57. surveys
58. mixpanel_integrations
59. cloud_spend_alerts
60. notification_preferences
61. comment_reactions
62. pricing_tiers
63. batch_actions

Se precisar de mais informações sobre alguma tabela específica, é só avisar!', additional_kwargs={'refusal': None}, response_metadata={'token_usage': {'completion_tokens': 365, 'prompt_tokens': 1159, 'total_tokens': 1524, 'completion_tokens_details': {'accepted_prediction_tokens': 0, 'audio_tokens': 0, 'reasoning_tokens': 0, 'rejected_prediction_tokens': 0}, 'prompt_tokens_details': {'audio_tokens': 0, 'cached_tokens': 0}}, 'model_provider': 'openai', 'model_name': 'gpt-4o-mini-2024-07-18', 'system_fingerprint': 'fp_f4ae844694', 'id': 'chatcmpl-D5aOKwXeM829or075KOdnoNuoJhkQ', 'service_tier': 'default', 'finish_reason': 'stop', 'logprobs': None}, id='lc_run--019c2991-171f-7f02-8aff-c2b904edd968-0', tool_calls=[], invalid_tool_calls=[], usage_metadata={'input_tokens': 1159, 'output_tokens': 365, 'total_tokens': 1524, 'input_token_details': {'audio': 0, 'cache_read': 0}, 'output_token_details': {'audio': 0, 'reasoning': 0}})], 'user_question': 'Quais são as minhas tabelas?', 'sql_attempts': 0, 'validation_feedback': ''}
=== RESULTADO ===
Query: 

Resultados:
...