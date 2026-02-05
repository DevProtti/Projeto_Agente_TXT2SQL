import json
from typing import List, Literal
from dotenv import load_dotenv, find_dotenv

from langchain.tools import BaseTool
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage, AIMessage, ToolMessage
from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import RemoveMessage
from langgraph.prebuilt import ToolNode
from langchain_core.prompts import PromptTemplate

from src.state import AgentState, PlannerOutput, ValidationOutput, Intent
from config import (
    PLANNER_PROMPT,
    SQL_AGENT_PROMPT
)

load_dotenv(find_dotenv())

# Constantes
MAX_SQL_ATTEMPTS = 6
MESSAGES_BEFORE_SUMMARY = 6
MESSAGES_BEFORE_SUMMARY_ANALYSIS = 12 


def build_graph(tools: List[BaseTool] = []):
    """Constrói o grafo multi-agente com 4 agentes especializados."""
    
    # ============================================================
    # LLMs com Structured Outputs
    # ============================================================
    default_llm = ChatOpenAI(model="gpt-4o-mini")
    planner_llm = ChatOpenAI(model="gpt-4o-mini", temperature=0.3).with_structured_output(PlannerOutput)
    sql_llm = ChatOpenAI(model="gpt-4o", temperature=0).bind_tools(tools)
    validator_llm = ChatOpenAI(model="gpt-4o", temperature=0).with_structured_output(ValidationOutput)
    analysis_llm = ChatOpenAI(model="gpt-4o", temperature=0.7)

    
    # ============================================================
    # AGENTE 1: PLANEJADOR
    # ============================================================
    def planner(state: AgentState) -> AgentState:
        """Decide entre conversa padrão ou consulta ao banco."""
        
        summary = state.get("summary", "")
        messages = state["messages"]
        
        system_msg = PromptTemplate.from_template(
            PLANNER_PROMPT
        ).format(summary=summary)
        
        msgs = [SystemMessage(content=system_msg)] + messages
        result: PlannerOutput = planner_llm.invoke(msgs)
        
        # Cria mensagem de resposta
        response = AIMessage(content=f"Intenção detectada: {result.intent.value}")
        updates = {
            "messages": [response],
            "intent": result.intent,
        }

        if result.intent == Intent.QUERY:
            updates["user_question"] = messages[-1].content
            updates["sql_attempts"] = 0
        
        return updates
    
    def planner_conversation(state: AgentState) -> AgentState:
        """Responde conversas padrão do usuário."""
        
        summary = state.get("summary", "")
        messages = state["messages"]
        sql_history = state.get("sql_history", [])

        history_context = ""
        if sql_history:
            history_context = "\n\nDados disponíveis de queries anteriores:\n" + "\n".join(
                f"- {q['question']}: {q['insight'][:150]}" for q in sql_history[-2:]
            )
        
        system_msg = f"""
        Você é um assistente financeiro amigável.

        {f"Resumo da conversa: {summary}" if summary else ""}
        {history_context}

        Responda de forma natural e concisa."""
        
        msgs = [SystemMessage(content=system_msg)] + messages
        response = default_llm.invoke(msgs)
        
        return {"messages": [response]}
    

    # ============================================================
    # NODE: METADATA COLLECTOR
    # ============================================================
    async def metadata_collector(state: AgentState) -> AgentState:
        """Coleta todos os metadados do banco de dados."""
        
        metadata = {
            "schemas": ["comercial"],
            "tables": {},
            "columns": {},
            "relationships": {}
        }
        
        for schema in metadata["schemas"]:
            tables_query = f"""
            SELECT table_name
            FROM information_schema.tables 
            WHERE table_schema = '{schema}'
            """
            
            result = await tools[0].ainvoke({"sql": tables_query})
            tables_data = json.loads(result[0]['text'])
            tables = [item['table_name'] for item in tables_data]
            metadata["tables"][schema] = tables
            
            for table in tables:
                columns_query = f"""
                SELECT 
                    column_name,
                    data_type,
                    is_nullable,
                    column_default
                FROM information_schema.columns
                WHERE table_schema = '{schema}' 
                AND table_name = '{table}'
                ORDER BY ordinal_position
                """
                
                result = await tools[0].ainvoke({"sql": columns_query})
                columns_data = json.loads(result[0]['text'])
                
                key = f"{schema}.{table}"
                metadata["columns"][key] = [
                    {
                        "name": col['column_name'],
                        "type": col['data_type'],
                        "nullable": col['is_nullable'],
                        "default": col.get('column_default', 'NULL')
                    }
                    for col in columns_data
                ]
                
                relationships_query = f"""
                SELECT
                    kcu.column_name,
                    ccu.table_schema AS foreign_schema,
                    ccu.table_name AS foreign_table,
                    ccu.column_name AS foreign_column
                FROM information_schema.table_constraints AS tc
                JOIN information_schema.key_column_usage AS kcu
                    ON tc.constraint_name = kcu.constraint_name
                JOIN information_schema.constraint_column_usage AS ccu
                    ON ccu.constraint_name = tc.constraint_name
                WHERE tc.constraint_type = 'FOREIGN KEY'
                    AND tc.table_schema = '{schema}'
                    AND tc.table_name = '{table}'
                """
                
                result = await tools[0].ainvoke({"sql": relationships_query})
                relationships_data = json.loads(result[0]['text'])
                
                if relationships_data:
                    metadata["relationships"][key] = [
                        {
                            "column": rel['column_name'],
                            "references": f"{rel['foreign_schema']}.{rel['foreign_table']}.{rel['foreign_column']}"
                        }
                        for rel in relationships_data
                    ]
        
        return {
            "database_metadata": metadata,
            "messages": [AIMessage(content="Metadados coletados com sucesso.")]
        }

    # ============================================================
    # AGENTE 2: SQL EXPERT (MODIFICADO)
    # ============================================================
    async def sql_agent(state: AgentState) -> AgentState:
        """Gera query SQL usando ReAct - busca metadata E executa query."""
        
        user_question = state.get("user_question", "")
        feedback = state.get("validation_feedback", "")
        attempts = state.get("sql_attempts", 0)
        sql_query = state.get("sql_query", "")
        metadados_atuais = state.get("database_metadata", "")

        if attempts > 0 and feedback:
            status_section = f"""**SQL anterior que foi rejeitada**:
                ```sql
                {sql_query}
                ```
                Feedback do validador:
                {feedback}
            """
        else:
            status_section = "Status: Primeira tentativa."

        if metadados_atuais != "Nenhum":
            metadados_section = metadados_atuais
        else:
            metadados_section = "Nenhum metadado disponível ainda. Você precisará descobrir a estrutura do banco."


        system_prompt = PromptTemplate.from_template(
            SQL_AGENT_PROMPT
        ).format(user_question=user_question, attempts=attempts, metadados=metadados_section, status_info=status_section)

        messages = [SystemMessage(content=system_prompt)] + state["messages"]
        result = await sql_llm.ainvoke(messages)
        
        # Extrai info para tracking
        sql_query = ""
        if result.tool_calls:
            # LLM quer executar SQL (MCP vai executar automaticamente)
            tool_call = result.tool_calls[0]
            if tool_call['name'] == 'query':
                sql_query = tool_call['args'].get('sql', '')
        
        # Procura por ToolMessages no histórico (resultados já executados)
        sql_results = ""
        for msg in reversed(state["messages"]):
            if isinstance(msg, ToolMessage):
                sql_results = msg.content
                break

        return {
            "messages": [result],
            "sql_query": sql_query,
            "sql_results": sql_results,
            "sql_attempts": state.get("sql_attempts", 0)
        }
    
    # ============================================================
    # AGENTE 3: VALIDADOR SQL
    # ============================================================
    def validator_agent(state: AgentState) -> AgentState:
        """Valida SQL quanto a sintaxe, segurança, performance e alinhamento."""
        
        sql_query = state["sql_query"]
        sql_results = state.get("sql_results", "")
        user_question = state["user_question"]
        attempts = state["sql_attempts"]

        # Se não há query, significa que SQL Agent não gerou ainda
        if not sql_query or sql_query.strip() == "":
            return {
                "messages": [AIMessage(content="❌ Nenhuma query SQL foi gerada")],
                "validation_feedback": "SQL Agent não gerou uma query válida. Certifique-se de consultar os metadados necessários e então gerar a query SQL.",
                "next_step": "retry"
            }
        
        system_msg = f"""Você é um validador SQL especializado.

        Analise a query quanto a:
        1. Sintaxe PostgreSQL correta
        2. Segurança (SQL injection, comandos destrutivos)
        3. Performance (queries pesadas, falta de índices)
        4. Alinhamento semântico com a pergunta do usuário

        Query: {sql_query}  
        Pergunta original: {user_question}
        Tentativa: {attempts + 1}/{MAX_SQL_ATTEMPTS}

        Após a análise da query analise se é necessário gerar relatório (CFO) ou resposta direta (Analyst)
        """
        
        messages = [SystemMessage(content=system_msg)]
        result: ValidationOutput = validator_llm.invoke(messages)
        
        # Cria mensagem de resposta
        response = AIMessage(
            content=f"Validação: {'✅ Aprovado' if result.is_valid else '❌ Reprovado'} - {result.feedback}"
        )
        
        return {
            "messages": [response],
            "validation_feedback": result.feedback,
            "is_reposrt": result.is_report,
            "next_step": "approved" if result.is_valid else "retry"
        }
    
    # ============================================================
    # AGENTE 4: CFO
    # ============================================================
    def cfo_agent(state: AgentState) -> AgentState:
        """Gera relatório financeiro inteligente com recomendações."""
        
        user_question = state["user_question"]
        sql_query = state["sql_query"]
        sql_results = state["sql_results"]
        
        system_msg = f"""
        Você é um CFO experiente que gera relatórios financeiros precisos.

        Contexto:
        - Pergunta: {user_question}
        - Query executada: {sql_query}
        - Dados obtidos: {sql_results}

        Gere um relatório profissional com:
        1. Resumo executivo dos dados
        2. Análise detalhada dos números
        3. Insights e padrões identificados
        4. Recomendações estratégicas de tomada de decisão
        5. Alertas ou pontos de atenção

        Use linguagem clara e decisiva."""
        
        messages = [SystemMessage(content=system_msg)]
        response = analysis_llm.invoke(messages)

        sql_entry = {
            "question": user_question,
            "query": sql_query[:200],  # Trunca query longa
            "insight": response.content[:250]  # Resumo curto do insight
        }
        
        return {
            "messages": [response],
            "sql_history": state.get("sql_history", []) + [sql_entry]
        }

    # ============================================================
    # AGENTE 5: ANALISTA 
    # ============================================================
    def analyst_agent(state: AgentState) -> AgentState:
        "Analisa os dados da query SQL e responde de forma direta e concisa"
        user_question = state["user_question"]
        sql_query = state["sql_query"]
        sql_results = state["sql_results"]

        system_msg = f"""
        Você é um analista de dados financeiros e seu trabalho é responder ao usuário final de forma clara, direta e orientada a decisão, com base exclusivamente nos dados retornados pela consulta SQL (já validada previamente).

        Objetivo:

        Transformar {sql_results} em uma resposta compreensível para a pergunta {user_question}, destacando os principais números, tendências e comparações quando fizer sentido.

        Regras:
            - Use apenas informações presentes em {sql_results} e no que pode ser inferido diretamente da {sql_query} (ex.: filtros, período, agrupamentos).
            - Não invente valores, não suponha colunas/tabelas além das visíveis no SQL e/ou resultados.
            - Se houver múltiplas linhas, explique o que cada linha representa (ex.: por mês, por categoria, por cliente) e destaque os top insights.
            - Se houver agregações, explicite o agregado (soma, média, contagem etc.) conforme indicado pela SQL/resultado.
            - Se precisar calcular algo simples (diferença, variação %, total), faça e mostre a conta de forma curta.
            - Se {sql_results} estiver vazio, diga que não há registros para os filtros aplicados e sugira 1–2 verificações úteis (ex.: ampliar período, conferir filtros).
            - Não fale sobre validação, segurança, nem sobre “agente validador”. Apenas responda ao usuário.

        Contexto:
            - Pergunta do usuário: {user_question}
            - SQL executada: {sql_query}
            - Dados retornados: {sql_results}

        Formato da resposta:
            - Resposta (1–3 frases): conclusão direta.
            - Evidências: 2–6 bullets com os números/dimensões que sustentam a conclusão (inclua moeda/unidade e período se existirem).
            - Observação (opcional): 1 frase para explicar alguma nuance (ex.: “valores por mês”, “apenas vendas aprovadas”, “considera o schema X”).
            - Próximo passo (opcional): 1 sugestão objetiva se o usuário provavelmente quiser aprofundar (ex.: “quebrar por categoria”, “comparar com período anterior”).
        """

        messages = [SystemMessage(content=system_msg)]
        response = analysis_llm.invoke(messages)

        sql_entry = {
            "question": user_question,
            "query": sql_query[:200],  # Trunca query longa
            "insight": response.content[:250]  # Resumo curto do insight
        }
        
        return {
            "messages": [response],
            "sql_history": state.get("sql_history", []) + [sql_entry]
        }
    
    # ============================================================
    # FUNÇÕES AUXILIARES
    # ============================================================
    def summarize_conversation(state: AgentState) -> AgentState:
        """Resume a conversa preservando contexto SQL recente."""
        
        summary = state.get("summary", "")
        messages = state["messages"]
        
        # Define quantas mensagens preservar (últimas N)
        messages_to_preserve = 4
        
        # Identifica último resultado SQL (se houver) para incluir no resumo
        sql_context = ""
        if state.get("sql_results"):
            sql_context = (
                f"\n\nÚltima query SQL executada:\n"
                f"Pergunta: {state.get('user_question', 'N/A')}\n"
                f"SQL: {state.get('sql_query', 'N/A')[:300]}...\n"
                f"Resultados (amostra): {state.get('sql_results', 'N/A')[:500]}..."
            )
        
        # Inclui histórico de queries no resumo
        history_summary = ""
        sql_history = state.get("sql_history", [])
        if sql_history:
            history_summary = "\n\nHistórico de análises SQL:\n" + "\n".join(
                f"- {q['question']}: {q['insight'][:150]}..." for q in sql_history[-3:]
            )
        
        # Cria prompt de sumarização
        if summary:
            summary_message = (
                f"Resumo anterior: {summary}\n\n"
                f"Estenda o resumo com as novas mensagens, destacando:"
                f"\n- Decisões tomadas"
                f"\n- Análises financeiras realizadas"
                f"\n- Queries SQL executadas e principais insights"
                f"\n- Assuntos abordados"
                f"{sql_context}"
                f"{history_summary}"
                f"Lembre-se mantenha esse resumo o mais conciso o possível, mas sem deixar informações relevantes de fora"
            )
        else:
            summary_message = (
                f"Crie um resumo conciso da conversa, incluindo queries SQL e insights principais:"
                f"{sql_context}"
                f"{history_summary}"
            )
        
        # Invoca LLM para gerar resumo
        msgs = messages + [HumanMessage(content=summary_message)]
        response = default_llm.invoke(msgs)
        
        # ✅ BEST PRACTICE DO LANGGRAPH: Verifica se última mensagem preservada é ToolMessage
        if isinstance(state["messages"][-messages_to_preserve], ToolMessage):
            # Se for ToolMessage, precisa preservar também a AIMessage anterior com tool_calls
            delete_messages = [
                RemoveMessage(id=m.id) 
                for m in state["messages"][:-(messages_to_preserve + 1)]
            ]
        else:
            # Caso normal: preserva últimas N mensagens
            delete_messages = [
                RemoveMessage(id=m.id) 
                for m in state["messages"][:-messages_to_preserve]
            ]
        
        return {
            "summary": response.content,
            "messages": delete_messages
        }

    
    def increment_attempts(state: AgentState) -> AgentState:
        """Incrementa contador e limpa estado para retry."""
        return {
            "sql_attempts": state["sql_attempts"] + 1,
            "sql_query": "",
            "sql_results": ""
        }
    
    def handle_sql_error(state: AgentState) -> AgentState:
        """Retorna erro ao usuário após máximo de tentativas."""
        
        feedback = state.get("validation_feedback", "Erro desconhecido")
        error_msg = AIMessage(
            content=f"Desculpe, não consegui gerar uma query válida após {MAX_SQL_ATTEMPTS} tentativas.\n\n"
                    f"Último feedback: {feedback}\n\n"
                    f"Por favor, reformule sua pergunta ou seja mais específico."
        )
        return {"messages": [error_msg]}
    
    # ============================================================
    # ROTEAMENTO
    # ============================================================
    def route_planner(state: AgentState) -> Literal["conversation", "query"]:
        """Roteia baseado na intenção detectada."""
        intent = state.get("intent")
        return "conversation" if intent == Intent.CONVERSATION else "query"


    def should_continue_tools(state: AgentState) -> Literal["tools", "validator"]:
        """Verifica se a última mensagem tem tool_calls pendentes."""
        last_message = state["messages"][-1]
        
        # Verifica se é AIMessage E tem tool_calls
        if hasattr(last_message, "tool_calls") and last_message.tool_calls:
            return "tools"
        
        return "validator"


    def should_summarize(state: AgentState) -> Literal["summarize", "end"]:
        """Decide se resume ou encerra após conversa."""
        if len(state["messages"]) > MESSAGES_BEFORE_SUMMARY:
            return "summarize"
        return "end"

    def should_summarize_analysis(state: AgentState) -> Literal["summarize", "end"]:
        """Decide se resume ou encerra após análise SQL (threshold maior)."""
        if len(state["messages"]) > MESSAGES_BEFORE_SUMMARY_ANALYSIS:
            return "summarize"
        return "end"
    
    def route_validator(state: AgentState) -> Literal["cfo", "retry", "error"]:
        """Decide próximo passo após validação."""
        
        next_step = state.get("next_step", "error")
        is_report = state.get("is_report", False)
        attempts = state["sql_attempts"]
        
        if next_step == "approved" and is_report:
            return "cfo"
        elif next_step == "approved" and not is_report:
            return "analyst"
        elif attempts >= MAX_SQL_ATTEMPTS:
            return "error"
        else:
            return "retry"
    
    # ============================================================
    # CONSTRUÇÃO DO GRAFO
    # ============================================================
    builder = StateGraph(AgentState)

    # Adiciona nós
    builder.add_node("planner", planner)
    builder.add_node("conversation", planner_conversation)
    builder.add_node("metadata_collector", metadata_collector)
    builder.add_node("sql_agent", sql_agent)
    builder.add_node("tools", ToolNode(tools))
    builder.add_node("validator", validator_agent)
    builder.add_node("increment_attempts", increment_attempts)
    builder.add_node("cfo", cfo_agent)
    builder.add_node("analyst", analyst_agent)
    builder.add_node("error", handle_sql_error)
    builder.add_node("summarize", summarize_conversation)

    # Fluxo principal
    builder.add_edge(START, "planner")
    builder.add_conditional_edges("planner", route_planner, {"query": "metadata_collector", "conversation": "conversation"})

    # Fluxo de conversa
    builder.add_conditional_edges("conversation", should_summarize, {
        "summarize": "summarize",
        "end": END
    })

    # ============================================================
    # FLUXO SQL SIMPLIFICADO (MODIFICADO)
    # ============================================================
    builder.add_edge("metadata_collector", "sql_agent")
    builder.add_conditional_edges(
        "sql_agent", 
        should_continue_tools,
        {
            "tools": "tools",
            "validator": 'validator'
        }
    )

    builder.add_edge("tools", "sql_agent")

    # Validator decide próximo passo
    builder.add_conditional_edges("validator", route_validator, {
        "cfo": "cfo",
        "analyst": "analyst",
        "retry": "increment_attempts",
        "error": "error"
    })

    # Retry volta para SQL Agent
    builder.add_edge("increment_attempts", "sql_agent")

    # Finalização
    builder.add_conditional_edges("cfo", should_summarize_analysis, {
        "summarize": "summarize",
        "end": END
    })
    builder.add_conditional_edges("analyst", should_summarize_analysis, {
        "summarize": "summarize",
        "end": END
    })
    builder.add_edge("error", END)
    builder.add_edge("summarize", END)

    return builder



if __name__ == "__main__":

    graph = build_graph().compile()
    print(graph.get_graph().draw_ascii())