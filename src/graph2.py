import json

from langchain.tools import BaseTool
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage, AIMessage, ToolMessage
from langgraph.graph import StateGraph, START, END
from langchain_core.prompts import PromptTemplate
from typing import List

from langgraph.prebuilt import ToolNode

from src.state import AgentState, PlannerOutput, ValidationOutput, Intent
from config import (
    PLANNER_PROMPT,
)



async def get_database_schema_postgres(mcp_tool, schema_name='comercial'):
    """
    Obtém o schema do banco de dados PostgreSQL usando uma tool MCP.
    
    Args:
        mcp_tool: Ferramenta MCP para executar queries no PostgreSQL
        schema_name: Nome do schema a ser consultado (padrão: 'public')
        
    Returns:
        str: Schema formatado do banco de dados
    """
    schema = ''
    
    # Query para obter todas as tabelas do schema
    tables_query = f"""
        SELECT table_name 
        FROM information_schema.tables 
        WHERE table_schema = '{schema_name}'
        ORDER BY table_name
    """
    
    # Executa a query usando a tool MCP e processa o retorno
    tables_result = await mcp_tool.ainvoke({"sql": tables_query})
    
    
    # Extrai o texto JSON do formato retornado
    tables_json_text = tables_result[0]['text']
    tables_data = json.loads(tables_json_text)
    
    # Processa cada tabela
    for table_row in tables_data:
        table_name = table_row['table_name']
        
        # Query para obter informações das colunas
        columns_query = f"""
            SELECT 
                column_name,
                data_type,
                character_maximum_length,
                is_nullable
            FROM information_schema.columns
            WHERE table_schema = '{schema_name}' 
            AND table_name = '{table_name}'
            ORDER BY ordinal_position
        """
        
        columns_result = await mcp_tool.ainvoke({"sql": columns_query})
        
        # Extrai o texto JSON do formato retornado
        columns_json_text = columns_result[0]['text']
        columns_data = json.loads(columns_json_text)
        
        # Formata o schema da tabela
        schema += f"Tabela: {table_name}\n"
        schema += "Colunas:\n"
        
        for column in columns_data:
            col_name = column['column_name']
            col_type = column['data_type']
            max_length = column.get('character_maximum_length')
            nullable = column['is_nullable']
            
            # Formata o tipo com tamanho se aplicável
            if max_length:
                type_str = f"{col_type}({max_length})"
            else:
                type_str = col_type
            
            # Adiciona informação de nullable
            nullable_str = "" if nullable == "YES" else " NOT NULL"
            
            schema += f" - {col_name} ({type_str}{nullable_str})\n"
        
        schema += '\n'
    
    return schema




def build_graph(tools: List[BaseTool] = []):

    default_llm = ChatOpenAI(model="gpt-4o-mini")
    planner_llm = ChatOpenAI(model="gpt-4o-mini", temperature=0.3).with_structured_output(PlannerOutput)
    sql_llm = ChatOpenAI(model="gpt-4o", temperature=0).bind_tools(tools)
    sql_writer_llm = ChatOpenAI(model="gpt-4o", temperature=0)
    validator_llm = ChatOpenAI(model="gpt-4o", temperature=0).with_structured_output(ValidationOutput)
    analysis_llm = ChatOpenAI(model="gpt-4o", temperature=0.7)

    def planner_node(state: AgentState) -> AgentState:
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
            updates["question"] = messages[-1].content
        
        return updates

    ## ================================================================================== ##
    ## FLUXO DE CONVERSA PADRÃO
    ## ================================================================================== ##

    def conversation_node(state: AgentState) -> AgentState:
        """Responde conversas padrão do usuário."""
        
        # summary = state.get("summary", "")
        messages = state["messages"]
        sql_history = state.get("sql", [])

        # history_context = ""
        # if sql_history:
        #     history_context = "\n\nDados disponíveis de queries anteriores:\n" + "\n".join(
        #         f"- {q['question']}: {q['interpretation'][:150]}" for q in sql_history[-2:]
        #     )
        
        # {f"Resumo da conversa: {summary}" if summary else ""}
        # {history_context}
        system_msg = f"""
        Você é um assistente financeiro amigável.
        Responda de forma natural e concisa."""
        
        msgs = [SystemMessage(content=system_msg)] + messages
        response = default_llm.invoke(msgs)
        
        return {"messages": [response]}

    ## ================================================================================== ##
    ## FLUXO DE QUERY SQL
    ## ================================================================================== ##
    async def search_engineer_node(state: AgentState):
        db_schema = await get_database_schema_postgres(tools[0])
        state["database_metadata"] = db_schema

        return state

    def sql_writer_node(state: AgentState):
        role_prompt = """
        Você é um especialista em PostgreSQL. Sua tarefa é escrever consultas SQL baseadas EXCLUSIVAMENTE no schema fornecido.

        REGRAS IMPORTANTES:
        1. Se a pergunta for sobre METADADOS (nomes de tabelas, colunas, estrutura do banco), NÃO escreva SQL.
        Em vez disso, responda: "METADATA_QUERY" seguido da resposta baseada no schema fornecido.
        
        2. Se a pergunta for sobre DADOS (vendas, clientes, valores), escreva a consulta SQL normalmente.

        3. Nunca consulte pg_tables, information_schema ou outras tabelas de sistema - use apenas o schema fornecido.
        
        4. Corrija eventuais erros de português ou inglês quando for realizar os filtros se necessário

        EXEMPLOS:

        Pergunta: "Quais são as minhas tabelas?"
        Resposta: METADATA_QUERY
        Tabelas disponíveis: vendas, clientes, produtos, pedidos

        Pergunta: "Quais colunas tem a tabela vendas?"
        Resposta: METADATA_QUERY
        Colunas da tabela vendas: id, data_venda, valor_total, cliente_id, produto_id

        Pergunta: "Qual foi o total de vendas em janeiro?"
        Resposta: SELECT SUM(valor_total) FROM vendas WHERE EXTRACT(MONTH FROM data_venda) = 1;
        """

        instruction = f"Esquema do banco de dados:\n{state['database_metadata']}\n"
        if len(state['reflect']) > 0:
            instruction += f"Considere os seguintes feedbacks:\n{chr(10).join(state['reflect'])}\n"
        instruction += f"\nPergunta: {state['question']}\n"
        
        messages = [
            SystemMessage(content=role_prompt),
            HumanMessage(content=instruction)
        ]
        
        response = sql_writer_llm.invoke(messages)
        content = response.content.strip()
        
        # Detecta se é uma pergunta de metadados
        if content.startswith("METADATA_QUERY"):
            state['sql'] = ""  # Não há SQL para executar
            state['interpretation'] = content.replace("METADATA_QUERY", "").strip()
            state['accepted'] = True  # Pula validação
        else:
            state['sql'] = content
        
        state['revision'] = state.get('revision', 0) + 1
        return state

    def qa_engineer_node(state: AgentState):
        role_prompt = """
        Você é um engenheiro de QA especializado no banco relacional PostgreSQL e sua sintaxe SQL. Sua tarefa é verificar se a consulta SQL fornecida responde corretamente à pergunta do usuário.
        """
        if not state.get('sql'):
            state['accepted'] = True
            return state

        instruction = f"Com base no seguinte esquema de banco de dados:\n{state['database_metadata']}\n"
        instruction += f"E na seguinte consulta SQL:\n{state['sql']}\n"
        instruction += f"Verifique se a consulta SQL pode completar a tarefa: {state['question']}\n"
        instruction += "Responda 'ACEITO' se estiver correta ou 'REJEITADO' se não estiver.\n"
        messages = [
            SystemMessage(content=role_prompt),
            HumanMessage(content=instruction)
        ]
        response = default_llm.invoke(messages)
        state['accepted'] = 'ACEITO' in response.content.upper()
        return state

    def chief_dba_node(state: AgentState):
        role_prompt = """
        Você é um DBA experiente, especialista em PostgreSQL. Sua tarefa é fornecer feedback detalhado para melhorar a consulta SQL fornecida.
        """
        instruction = f"Com base no seguinte esquema de banco de dados:\n{state['database_metadata']}\n"
        instruction += f"E na seguinte consulta SQL:\n{state['sql']}\n"
        instruction += f"Por favor, forneça recomendações úteis e detalhadas para ajudar a melhorar a consulta SQL para a tarefa: {state['question']}\n"
        messages = [
            SystemMessage(content=role_prompt),
            HumanMessage(content=instruction)
        ]
        response = default_llm.invoke(messages)
        state['reflect'].append(response.content)
        return state

    async def execute_query_node(state: AgentState):
        """Prepara mensagem para execução da tool."""
        
        role_prompt = """
        Você é um executor de código SQL para Postgres. Execute a query fornecida usando a ferramenta disponível.
         """
        
        query = state["sql"]
        instruction = f"Execute esta query SQL no banco de dados: {query}"
        
        messages = [
            SystemMessage(content=role_prompt),
            HumanMessage(content=instruction)
        ]
        
        # LLM gera tool_calls
        response = await sql_llm.ainvoke(messages)
        
        return {"messages": [response]}
        
    

    def interpret_results_node(state: AgentState):
        # Caso 1: METADATA_QUERY (sem SQL)
        if not state.get('sql'):
            interpretation = state.get('interpretation', 'Informação não disponível')
            return {
                'messages': [AIMessage(content=interpretation)]
            }
        
        # Caso 2: Query SQL - extrai resultados da ToolMessage
        role_prompt = """
        Você é um assistente especializado em interpretar resultados de consultas SQL com a sintaxe do PostgreSQL, explicá-los em linguagem natural e sugerir tomadas de decisões apropriadas. 
        Sua tarefa é analisar os resultados da consulta, fornecer uma resposta clara e concisa à pergunta original do usuário e sugerir um tipo de tomada de decisão que o usuário pode ter
        """
        
        # Extrai a última ToolMessage do histórico
        messages = state["messages"]
        tool_message = None
        
        for msg in reversed(messages):
            if isinstance(msg, ToolMessage):
                tool_message = msg
                break
        
        if not tool_message:
            return {
                'messages': [AIMessage(content="Não foi possível obter os resultados da query.")]
            }
        
        # Extrai resultados do formato específico da sua MCP tool
        try:
            # tool_message.content é uma lista: [{"type": "text", "text": [...]}]
            content_items = tool_message.content
            
            if isinstance(content_items, list) and len(content_items) > 0:
                # Pega o primeiro item
                first_item = content_items[0]
                
                # Verifica se tem o campo 'text'
                if isinstance(first_item, dict) and 'text' in first_item:
                    # O 'text' é uma lista com os resultados
                    results = first_item['text']
                    parsed_output = results  # Já é uma lista de dicts
                else:
                    parsed_output = content_items
            else:
                # Fallback: tenta como string
                parsed_output = str(content_items)
            
            print(f"✅ Resultados extraídos: {parsed_output}")
            
        except Exception as e:
            print(f"❌ Erro ao extrair resultados: {e}")
            parsed_output = f"Erro ao processar resultados: {str(e)}"
        
        # Monta a instrução com os resultados
        instruction = f"Pergunta original: {state['question']}\n"
        instruction += f"Consulta SQL executada: {state['sql']}\n"
        instruction += f"Resultados da consulta: {parsed_output}\n"
        instruction += "Por favor, interprete esses resultados, responda à pergunta original em linguagem natural e sugira um tipo de tomada de decisão se aplicável, especialmente quando houver dados numéricos e comparações. Se a resposta for tipo O maior ou o mais caro, indicando unidade máxima, evite plotar gráficos"
        
        interpretation_messages = [
            SystemMessage(content=role_prompt),
            HumanMessage(content=instruction)
        ]
        
        response = default_llm.invoke(interpretation_messages)
        
        return {
            'interpretation': response.content,
            'messages': [response]
        }

    def after_sql_writer(state: AgentState):
        if not state.get('sql'):
            return 'interpret_results'  # Pula qa_engineer
        return 'qa_engineer'

    def should_execute_query(state: AgentState):
        """Decide se deve executar SQL ou pular para interpretação."""
        # Se não há SQL (pergunta de metadados), pula execução
        if not state.get('sql'):
            return 'interpret_results'
        
        # Se aceito ou atingiu max revisões, executa
        if state['accepted'] or state['revision'] >= state['max_revision']:
            return 'execute_query'
        
        # Caso contrário, vai para DBA revisar
        return 'chief_dba'


    builder = StateGraph(AgentState)

    # Adicionar nós ao grafo
    builder.add_node('planner', planner_node)
    builder.add_node('conversation', conversation_node)
    builder.add_node('search_engineer', search_engineer_node)
    builder.add_node('sql_writer', sql_writer_node)
    builder.add_node('qa_engineer', qa_engineer_node)
    builder.add_node('chief_dba', chief_dba_node)
    builder.add_node('execute_query', execute_query_node)
    builder.add_node('tools', ToolNode(tools))
    builder.add_node('interpret_results', interpret_results_node)


    # Definir as arestas entre os nós
    builder.add_edge(START, "planner")
    builder.add_conditional_edges(
        "planner", 
        lambda state: 'search_engineer' if state['intent'] == 'query' else 'conversation',
        {'search_engineer': 'search_engineer', 'conversation': 'conversation'}
    )
    builder.add_edge('conversation', END)
    builder.add_edge('search_engineer', 'sql_writer')
    builder.add_edge('sql_writer', 'qa_engineer')
    builder.add_conditional_edges(
        'sql_writer',
        after_sql_writer,
        {
            'qa_engineer': 'qa_engineer',
            'interpret_results': 'interpret_results'
        }
    )   
    # Aresta condicional do qa_engineer
    builder.add_conditional_edges(
        'qa_engineer',
        should_execute_query,
        {
            'execute_query': 'execute_query',
            'chief_dba': 'chief_dba',
            'interpret_results': 'interpret_results'  # Nova rota
        }
    )

    builder.add_edge('chief_dba', 'sql_writer')
    builder.add_edge('execute_query', 'tools')
    builder.add_edge('tools', 'interpret_results')

    builder.add_edge('interpret_results', END)

    # Definir o ponto de entrada
    builder.set_entry_point('planner')
    return builder