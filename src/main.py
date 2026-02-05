import os
from contextlib import asynccontextmanager
from typing import List
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain.tools import BaseTool
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langfuse import propagate_attributes
from langfuse.langchain import CallbackHandler

from .graph2 import build_graph
from config import load_mcp_config


# ============================================================
# SCHEMAS
# ============================================================
class ChatRequest(BaseModel):
    message: str
    thread_id: str  # Usado tanto para checkpointer quanto para session_id do Langfuse


class ChatResponse(BaseModel):
    response: str
    thread_id: str


# ============================================================
# GLOBAL STATE
# ============================================================
_checkpointer_context = None


# ============================================================
# LIFECYCLE
# ============================================================
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Inicializa MCP client, checkpointer e constrói o grafo."""
    
    global _checkpointer_context
    
    # 1. Carrega configuração
    mcp_config = load_mcp_config()
    postgres_conn = os.environ.get("DB_URI_LANGGRAPH_SCHEMA", "")
    print(mcp_config)
    # 2. Inicializa checkpointer PostgreSQL (context manager)
    _checkpointer_context = AsyncPostgresSaver.from_conn_string(postgres_conn)
    checkpointer = await _checkpointer_context.__aenter__()
    await checkpointer.setup()
    
    # 3. Inicializa cliente MCP e obtém tools
    mcp_client = MultiServerMCPClient(connections=mcp_config)
    tools: List[BaseTool] = await mcp_client.get_tools()
        
    # 4. Constrói grafo com checkpointer
    graph_builder = build_graph(tools)
    app.state.graph = graph_builder.compile(checkpointer=checkpointer)
    
    # 5. Inicializa Langfuse (opcional)
    try:
        app.state.langfuse_handler = CallbackHandler()
        print("✅ Langfuse callback inicializado")
    except Exception as e:
        print(f"⚠️  Langfuse não configurado: {e}")
        app.state.langfuse_handler = None
    
    print(f"✅ Grafo inicializado com {len(tools)} tools e checkpointer PostgreSQL")
    
    yield
    
    # Cleanup
    app.state.graph = None
    
    if _checkpointer_context:
        await _checkpointer_context.__aexit__(None, None, None)


# ============================================================
# APP
# ============================================================
app = FastAPI(
    title="Finance Agent API",
    description="API multi-agente para análise financeira inteligente",
    lifespan=lifespan
)


# ============================================================
# ENDPOINTS
# ============================================================
@app.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """
    Endpoint principal de chat com o sistema multi-agente.
    
    - Checkpointer: gerencia estado por thread_id
    - Langfuse: agrupa traces por session_id (usando mesmo thread_id)
    """
    
    if not hasattr(app.state, "graph"):
        raise HTTPException(status_code=500, detail="Grafo não inicializado")
    
    # Configura thread_id para checkpointer
    config = {
        "configurable": {"thread_id": request.thread_id}
    }
    
    # Adiciona callback do Langfuse se disponível
    if app.state.langfuse_handler:
        config["callbacks"] = [app.state.langfuse_handler]
    
    # Prepara input
    from langchain_core.messages import HumanMessage
    input_data = {
        "messages": [HumanMessage(content=request.message)]
    }
    
    # Executa o grafo COM propagação de session_id para Langfuse
    try:
        # Propaga session_id para todos os traces/observations do Langfuse
        with propagate_attributes(session_id=request.thread_id):
            result = await app.state.graph.ainvoke(input_data, config=config)
        
        # Extrai resposta
        last_message = result["messages"][-1]
        response_text = last_message.content if hasattr(last_message, "content") else str(last_message)
        
        return ChatResponse(
            response=response_text,
            thread_id=request.thread_id
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erro ao processar: {str(e)}")


@app.post("/chat/stream")
async def chat_stream(request: ChatRequest):
    """
    Endpoint de streaming para respostas em tempo real.
    Também propaga session_id para Langfuse.
    """
    
    if not hasattr(app.state, "graph"):
        raise HTTPException(status_code=500, detail="Grafo não inicializado")
    
    from fastapi.responses import StreamingResponse
    from langchain_core.messages import HumanMessage
    import json
    
    config = {
        "configurable": {"thread_id": request.thread_id}
    }
    
    if app.state.langfuse_handler:
        config["callbacks"] = [app.state.langfuse_handler]
    
    input_data = {
        "messages": [HumanMessage(content=request.message)]
    }
    
    async def generate():
        try:
            # Propaga session_id para todos os traces
            with propagate_attributes(session_id=request.thread_id):
                async for chunk in app.state.graph.astream(
                    input_data,
                    config=config,
                    stream_mode="values"
                ):
                    if "messages" in chunk and len(chunk["messages"]) > 0:
                        last_msg = chunk["messages"][-1]
                        content = last_msg.content if hasattr(last_msg, "content") else str(last_msg)
                        
                        yield f"data: {json.dumps({'content': content, 'thread_id': request.thread_id})}\n\n"
                
                yield "data: [DONE]\n\n"
            
        except Exception as e:
            yield f"data: {json.dumps({'error': str(e)})}\n\n"
    
    return StreamingResponse(generate(), media_type="text/event-stream")


@app.delete("/chat/{thread_id}")
async def reset_thread(thread_id: str):
    """
    Reseta uma thread específica no checkpointer.
    Nota: Não apaga dados do Langfuse (sessions permanecem para análise).
    """
    
    if not hasattr(app.state, "graph") or not app.state.graph.checkpointer:
        raise HTTPException(status_code=500, detail="Checkpointer não disponível")
    
    try:
        await app.state.graph.checkpointer.adelete_thread(thread_id)
        
        return {
            "message": f"Thread {thread_id} deletada no checkpointer",
            "note": "Histórico do Langfuse permanece disponível para análise"
        }
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erro ao deletar: {str(e)}")


@app.get("/chat/{thread_id}/history")
async def get_thread_history(thread_id: str):
    """
    Retorna o histórico completo de uma thread do checkpointer.
    """
    
    if not hasattr(app.state, "graph") or not app.state.graph.checkpointer:
        raise HTTPException(status_code=500, detail="Checkpointer não disponível")
    
    try:
        config = {"configurable": {"thread_id": thread_id}}
        state = await app.state.graph.aget_state(config)
        
        if not state or not state.values:
            return {"thread_id": thread_id, "messages": []}
        
        messages = state.values.get("messages", [])
        langfuse_project_id = os.environ.get("LANGFUSE_PROJECT_ID", "<your-project-id>")
        return {
            "thread_id": thread_id,
            "messages": [
                {
                    "type": msg.__class__.__name__,
                    "content": msg.content if hasattr(msg, "content") else str(msg)
                }
                for msg in messages
            ],
            "next_step": state.next if state.next else None,
            "langfuse_session_url": f"https://cloud.langfuse.com/project/{langfuse_project_id}/sessions/{thread_id}"
        }
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erro ao buscar histórico: {str(e)}")


@app.get("/health")
async def health():
    """Health check do sistema."""
    
    has_graph = hasattr(app.state, "graph") and app.state.graph is not None
    has_checkpointer = has_graph and app.state.graph.checkpointer is not None
    has_langfuse = hasattr(app.state, "langfuse_handler") and app.state.langfuse_handler is not None
    
    return {
        "status": "healthy" if has_graph else "unhealthy",
        "graph_loaded": has_graph,
        "checkpointer_enabled": has_checkpointer,
        "langfuse_enabled": has_langfuse
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)