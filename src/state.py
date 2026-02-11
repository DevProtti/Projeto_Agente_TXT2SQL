from typing import Annotated, TypedDict, Optional, List, Dict
from enum import Enum
from pydantic import BaseModel, Field
from langgraph.graph.message import add_messages
from langchain_core.messages import AnyMessage, ToolMessage
from operator import add

# ============================================================
# ENUMS
# ============================================================
class Intent(str, Enum):
    """Intenção detectada pelo planejador."""
    CONVERSATION = "conversation"
    QUERY = "query"


class Severity(str, Enum):
    """Severidade da validação SQL."""
    CRITICAL = "critical"
    WARNING = "warning"
    OK = "ok"


# ============================================================
# PYDANTIC MODELS (Structured Outputs)
# ============================================================
class PlannerOutput(BaseModel):
    intent: Intent = Field(description="Intenção detectada: conversation ou query")
    reasoning: str


class ValidationOutput(BaseModel):
    """Output estruturado do agente validador."""
    is_valid: bool = Field(description="Se a query SQL é válida")
    is_report: bool = Field(description="Se requer relatório CFO ou resposta simples")
    feedback: str = Field(description="Feedback sobre a validação")
    severity: Severity


# ============================================================
# STATE
# ============================================================
# class AgentState(TypedDict):
#     """Estado compartilhado entre todos os agentes."""
    
#     # Mensagens da conversa
#     messages: Annotated[list[AnyMessage], add_messages]
    
#     # Contexto do planejador
#     summary: Optional[str]  # Resumo da conversa (apenas planejador)
#     intent: Optional[Intent]  # Intenção detectada
    
#     # Dados do fluxo SQL
#     user_question: Optional[str]  # Pergunta original do usuário
#     sql_query: Optional[str]  # Query SQL gerada
#     sql_results: Optional[str]  # Resultados da execução (preenchido por tools)
#     is_report: bool 
#     sql_attempts: int  # Contador de tentativas
#     validation_feedback: Optional[str]  # Feedback do validador
    
#     # Controle de fluxo
#     next_step: Optional[str]  # Próximo nó a executar

#     # Histórico de queries
#     sql_history: List[dict] 

#     database_metadata: DatabaseMetadata

class AgentState(TypedDict):
    messages: Annotated[List[AnyMessage], add_messages]
    question: str
    database_metadata: str
    intent: Optional[Intent]
    sql: str
    reflect: Annotated[List[str], add]
    accepted: bool
    revision: int
    max_revision: int
    results: Optional[List[AnyMessage]]
    interpretation: str
    summary: str
    