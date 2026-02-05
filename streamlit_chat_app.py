import streamlit as st
import requests
import uuid
import json
import os
from datetime import datetime
from typing import List, Dict, Optional
from pathlib import Path

# ============================================================
# CONFIGURAÇÕES
# ============================================================

API_BASE_URL = "http://localhost:8000"  # Ajuste conforme necessário
CONVERSATIONS_DIR = Path("conversations_data")  # Diretório para persistência local

st.set_page_config(
    page_title="Finance Agent Chat",
    page_icon="💬",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ============================================================
# PERSISTÊNCIA LOCAL
# ============================================================

def ensure_data_directory():
    """Garante que o diretório de dados existe."""
    CONVERSATIONS_DIR.mkdir(exist_ok=True)

def save_conversations_to_disk():
    """Salva todas as conversas em arquivo JSON."""
    ensure_data_directory()

    # Converte datetime para string para serialização
    conversations_serializable = {}
    for conv_id, conv_data in st.session_state.conversations.items():
        conversations_serializable[conv_id] = {
            "thread_id": conv_data["thread_id"],
            "title": conv_data["title"],
            "created_at": conv_data["created_at"].isoformat(),
            "messages": conv_data["messages"]
        }

    file_path = CONVERSATIONS_DIR / "conversations.json"
    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(conversations_serializable, f, ensure_ascii=False, indent=2)

def load_conversations_from_disk() -> Dict:
    """Carrega conversas do arquivo JSON."""
    ensure_data_directory()
    file_path = CONVERSATIONS_DIR / "conversations.json"

    if not file_path.exists():
        return {}

    try:
        with open(file_path, "r", encoding="utf-8") as f:
            conversations_data = json.load(f)

        # Converte string de volta para datetime
        for conv_id, conv_data in conversations_data.items():
            conv_data["created_at"] = datetime.fromisoformat(conv_data["created_at"])

        return conversations_data
    except Exception as e:
        st.error(f"Erro ao carregar conversas: {e}")
        return {}

# ============================================================
# FUNÇÕES DE API COM DEBUG MELHORADO
# ============================================================

def send_message(message: str, thread_id: str) -> Optional[Dict]:
    """Envia mensagem para a API e retorna a resposta."""
    try:
        # Validações básicas
        if not message or not message.strip():
            st.error("❌ Mensagem vazia!")
            return None

        if not thread_id or not thread_id.strip():
            st.error("❌ Thread ID vazio!")
            return None

        # Payload para enviar
        payload = {
            "message": str(message).strip(),
            "thread_id": str(thread_id).strip()
        }

        # Debug no console
        print(f"\n{'='*60}")
        print(f"🔍 DEBUG - Enviando para API:")
        print(f"{'='*60}")
        print(f"URL: {API_BASE_URL}/chat")
        print(f"Payload: {payload}")
        print(f"Message length: {len(payload['message'])}")
        print(f"Thread ID: {payload['thread_id']}")
        print(f"Message type: {type(payload['message'])}")
        print(f"Thread ID type: {type(payload['thread_id'])}")
        print(f"{'='*60}\n")

        response = requests.post(
            f"{API_BASE_URL}/chat",
            json=payload,
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json"
            },
            timeout=120
        )

        # Debug da resposta
        print(f"\n{'='*60}")
        print(f"📥 DEBUG - Resposta da API:")
        print(f"{'='*60}")
        print(f"Status Code: {response.status_code}")
        print(f"Response Headers: {dict(response.headers)}")

        if response.status_code != 200:
            print(f"Response Body: {response.text}")
            print(f"{'='*60}\n")
            st.error(f"❌ Erro HTTP {response.status_code}")
            with st.expander("🔍 Ver detalhes do erro"):
                st.code(response.text)
            return None

        print(f"Response Body (primeiros 200 chars): {response.text[:200]}...")
        print(f"{'='*60}\n")

        response.raise_for_status()
        return response.json()

    except requests.exceptions.Timeout:
        st.error("⏱️ Timeout: A API demorou mais de 120 segundos")
        return None
    except requests.exceptions.ConnectionError as e:
        st.error(f"🔌 Erro de conexão com {API_BASE_URL}")
        st.info("💡 Verifique se a API está rodando: `curl http://localhost:8000/health`")
        print(f"Connection error: {e}")
        return None
    except requests.exceptions.JSONDecodeError as e:
        st.error(f"📄 Erro ao decodificar JSON da resposta")
        print(f"JSON decode error: {e}")
        if 'response' in locals():
            print(f"Response text: {response.text}")
        return None
    except Exception as e:
        st.error(f"❌ Erro inesperado: {str(e)}")
        print(f"\nException details:")
        print(f"Type: {type(e).__name__}")
        print(f"Message: {e}")
        import traceback
        traceback.print_exc()
        return None

def delete_thread(thread_id: str) -> bool:
    """Deleta uma thread no checkpointer do backend."""
    try:
        response = requests.delete(
            f"{API_BASE_URL}/chat/{thread_id}",
            timeout=30
        )
        response.raise_for_status()
        return True
    except Exception as e:
        st.error(f"Erro ao deletar thread no backend: {str(e)}")
        return False

def check_health() -> Dict:
    """Verifica saúde da API."""
    try:
        response = requests.get(f"{API_BASE_URL}/health", timeout=5)
        response.raise_for_status()
        return response.json()
    except:
        return {"status": "unhealthy"}

# ============================================================
# GERENCIAMENTO DE CONVERSAS
# ============================================================

def initialize_session_state():
    """Inicializa ou restaura o estado da sessão."""

    # Carrega conversas do disco (persistência entre recarregamentos)
    if "conversations" not in st.session_state:
        st.session_state.conversations = load_conversations_from_disk()

    # ID da conversa atual
    if "current_conversation_id" not in st.session_state:
        # Se não há conversa, cria a primeira
        if not st.session_state.conversations:
            create_new_conversation()
        else:
            # Carrega a mais recente
            st.session_state.current_conversation_id = max(
                st.session_state.conversations.keys(),
                key=lambda k: st.session_state.conversations[k]["created_at"]
            )

    # Flag para indicar se houve mudança (para salvar no disco)
    if "conversations_changed" not in st.session_state:
        st.session_state.conversations_changed = False

def create_new_conversation():
    """Cria uma nova conversa com thread_id único."""
    conversation_id = str(uuid.uuid4())
    thread_id = f"chat_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}"

    st.session_state.conversations[conversation_id] = {
        "thread_id": thread_id,
        "title": f"Conversa {len(st.session_state.conversations) + 1}",
        "created_at": datetime.now(),
        "messages": []  # Histórico completo mantido localmente
    }

    st.session_state.current_conversation_id = conversation_id
    st.session_state.conversations_changed = True
    save_conversations_to_disk()

    print(f"✨ Nova conversa criada: {thread_id}")
    return conversation_id

def delete_conversation(conversation_id: str):
    """Deleta uma conversa localmente e no backend."""
    if conversation_id in st.session_state.conversations:
        thread_id = st.session_state.conversations[conversation_id]["thread_id"]

        # Deleta no backend (reseta checkpointer)
        delete_thread(thread_id)

        # Remove localmente
        del st.session_state.conversations[conversation_id]
        st.session_state.conversations_changed = True
        save_conversations_to_disk()

        # Se deletou a conversa atual, seleciona outra ou cria nova
        if st.session_state.current_conversation_id == conversation_id:
            if st.session_state.conversations:
                st.session_state.current_conversation_id = max(
                    st.session_state.conversations.keys(),
                    key=lambda k: st.session_state.conversations[k]["created_at"]
                )
            else:
                create_new_conversation()

def get_current_conversation() -> Optional[Dict]:
    """Retorna a conversa atual."""
    conv_id = st.session_state.get("current_conversation_id")
    if conv_id and conv_id in st.session_state.conversations:
        return st.session_state.conversations[conv_id]
    return None

def add_message_to_conversation(role: str, content: str):
    """
    Adiciona mensagem ao histórico local (SEM sumarização).
    Este é o histórico completo mantido apenas no frontend.
    """
    current_conv = get_current_conversation()
    if current_conv:
        current_conv["messages"].append({
            "role": role,
            "content": content,
            "timestamp": datetime.now().isoformat()
        })
        st.session_state.conversations_changed = True
        save_conversations_to_disk()

# ============================================================
# INTERFACE - SIDEBAR
# ============================================================

def render_sidebar():
    """Renderiza sidebar com lista de conversas."""
    with st.sidebar:
        st.title("💬 Conversas")

        # Status da API
        health = check_health()
        status_color = "🟢" if health.get("status") == "healthy" else "🔴"
        st.caption(f"{status_color} API Status: {health.get('status', 'unknown')}")

        # Info sobre persistência
        st.caption("💾 Histórico completo salvo localmente")

        st.divider()

        # Botão para nova conversa
        if st.button("➕ Nova Conversa", use_container_width=True, type="primary"):
            create_new_conversation()
            st.rerun()

        st.divider()

        # Lista de conversas (ordenadas por data, mais recente primeiro)
        if st.session_state.conversations:
            sorted_convs = sorted(
                st.session_state.conversations.items(),
                key=lambda x: x[1]["created_at"],
                reverse=True
            )

            for conv_id, conv_data in sorted_convs:
                col1, col2 = st.columns([4, 1])

                with col1:
                    # Botão para selecionar conversa
                    is_current = conv_id == st.session_state.current_conversation_id
                    button_type = "primary" if is_current else "secondary"

                    # Mostra contador de mensagens
                    msg_count = len(conv_data["messages"])
                    title_with_count = f"{conv_data['title']} ({msg_count})"

                    if st.button(
                        title_with_count,
                        key=f"select_{conv_id}",
                        use_container_width=True,
                        type=button_type,
                        disabled=is_current
                    ):
                        st.session_state.current_conversation_id = conv_id
                        st.rerun()

                with col2:
                    # Botão para deletar
                    if st.button("🗑️", key=f"delete_{conv_id}"):
                        delete_conversation(conv_id)
                        st.rerun()

                # Exibe data de criação e thread_id
                st.caption(f"📅 {conv_data['created_at'].strftime('%d/%m/%Y %H:%M')}")
                st.caption(f"🔖 {conv_data['thread_id'][:30]}...")
                st.divider()

# ============================================================
# INTERFACE - CHAT PRINCIPAL
# ============================================================

def render_chat():
    """Renderiza área principal do chat."""
    current_conv = get_current_conversation()

    if not current_conv:
        st.error("Nenhuma conversa selecionada")
        return

    # Validação adicional
    if not current_conv.get("thread_id"):
        st.error("Thread ID inválido! Criando nova conversa...")
        create_new_conversation()
        st.rerun()
        return

    # Título da conversa atual
    st.title(current_conv["title"])
    st.caption(f"Thread ID: `{current_conv['thread_id']}`")
    st.caption(f"💬 Total de mensagens: {len(current_conv['messages'])} (histórico completo)")

    # Container para mensagens
    chat_container = st.container()

    with chat_container:
        # Exibe histórico COMPLETO de mensagens (sem sumarização)
        for msg in current_conv["messages"]:
            with st.chat_message(msg["role"]):
                st.markdown(msg["content"])
                # Exibe timestamp (opcional - descomente se quiser ver)
                # if "timestamp" in msg:
                #     st.caption(f"🕐 {msg['timestamp']}")

    # Input de mensagem
    if prompt := st.chat_input("Digite sua mensagem..."):
        # Validação
        if not prompt.strip():
            st.warning("⚠️ Por favor, digite uma mensagem")
            return

        # Adiciona mensagem do usuário ao histórico LOCAL
        add_message_to_conversation("user", prompt)

        # Exibe mensagem do usuário imediatamente
        with st.chat_message("user"):
            st.markdown(prompt)

        # Envia para API e aguarda resposta
        with st.chat_message("assistant"):
            with st.spinner("Pensando..."):
                response = send_message(prompt, current_conv["thread_id"])

                if response:
                    assistant_message = response.get("response", "")
                    st.markdown(assistant_message)

                    # Adiciona resposta ao histórico LOCAL (completo, sem sumarização)
                    add_message_to_conversation("assistant", assistant_message)
                else:
                    st.error("Falha ao obter resposta da API")
                    st.info("💡 Verifique os logs do terminal para mais detalhes")

        st.rerun()

# ============================================================
# FERRAMENTAS ADICIONAIS
# ============================================================

def render_export_button():
    """Botão para exportar conversa completa."""
    current_conv = get_current_conversation()
    if current_conv and current_conv["messages"]:
        # Prepara conteúdo para export
        export_data = {
            "thread_id": current_conv["thread_id"],
            "title": current_conv["title"],
            "created_at": current_conv["created_at"].isoformat(),
            "total_messages": len(current_conv["messages"]),
            "messages": current_conv["messages"]
        }

        with st.sidebar:
            st.download_button(
                label="📥 Exportar Histórico Completo",
                data=json.dumps(export_data, ensure_ascii=False, indent=2),
                file_name=f"{current_conv['thread_id']}_full_history.json",
                mime="application/json",
                use_container_width=True
            )

def render_clear_all_conversations():
    """Botão para limpar todas as conversas (com confirmação)."""
    with st.sidebar:
        st.divider()
        if "confirm_clear_all" not in st.session_state:
            st.session_state.confirm_clear_all = False

        if not st.session_state.confirm_clear_all:
            if st.button("🗑️ Limpar Todas as Conversas", use_container_width=True):
                st.session_state.confirm_clear_all = True
                st.rerun()
        else:
            st.warning("⚠️ Isso irá deletar TODAS as conversas!")
            col1, col2 = st.columns(2)
            with col1:
                if st.button("✓ Confirmar", use_container_width=True, type="primary"):
                    # Deleta todas as threads no backend
                    for conv_data in st.session_state.conversations.values():
                        delete_thread(conv_data["thread_id"])

                    # Limpa localmente
                    st.session_state.conversations = {}
                    save_conversations_to_disk()
                    st.session_state.confirm_clear_all = False

                    # Cria nova conversa
                    create_new_conversation()
                    st.rerun()

            with col2:
                if st.button("✗ Cancelar", use_container_width=True):
                    st.session_state.confirm_clear_all = False
                    st.rerun()

# ============================================================
# MAIN
# ============================================================

def main():
    # Inicializa estado da sessão
    initialize_session_state()

    # Renderiza interface
    render_sidebar()
    render_export_button()
    render_clear_all_conversations()
    render_chat()

if __name__ == "__main__":
    main()
