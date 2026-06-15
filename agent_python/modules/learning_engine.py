"""
=============================================================================
  LEARNING ENGINE - Sistema de Aprendizado Persistente (v6.6)
=============================================================================
  O agente APRENDE com cada sessao:
  
  1. MEMORIA DE POPUPS: Lembra quais popups apareceram e como fechar
  2. MEMORIA DE TELAS: Reconhece telas ja vistas e sabe o que fazer
  3. MEMORIA DE ERROS: Lembra erros passados e como evitar
  4. MEMORIA DE CLIENTES: Padroes de clientes processados
  5. DECISOES ADAPTATIVAS: Melhora tempos, estrategias, prioridades
  6. FEEDBACK LOOP: Sucesso/falha atualizam pesos das estrategias
  
  ARMAZENAMENTO: JSON persistente em disco
  LOCAL: agent_python/data/learning_memory.json
  
  FILOSOFIA: "Errou uma vez, NUNCA mais repete"
=============================================================================
"""

import json
import os
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional, Tuple
from collections import defaultdict

logger = logging.getLogger("agent.learning")


class LearningEngine:
    """Motor de aprendizado que NUNCA esquece.
    
    Armazena em disco (JSON) todas as experiencias do agente.
    Cada sessao contribui para decisoes mais inteligentes.
    """

    MEMORY_VERSION = "6.6"

    def __init__(self, data_dir: str = "agent_python/data"):
        self.data_dir = data_dir
        os.makedirs(data_dir, exist_ok=True)
        
        self.memory_file = os.path.join(data_dir, "learning_memory.json")
        self.memory: Dict[str, Any] = self._load_memory()
        
        # Cache de decisoes rapidas (in-memory para sessao atual)
        self._decision_cache: Dict[str, str] = {}
        
        # Contadores de sessao
        self._session_successes = 0
        self._session_failures = 0
        self._session_start = datetime.now()
        
        logger.info(f"[LEARNING] Motor de aprendizado v{self.MEMORY_VERSION}")
        logger.info(f"[LEARNING] Memoria: {self.memory_file}")
        logger.info(f"[LEARNING] Experiencias: {self._count_total_experiences()}")
        logger.info(f"[LEARNING] Sessoes anteriores: {self.memory.get('total_sessions', 0)}")

    # =========================================================================
    # PERSISTENCIA
    # =========================================================================

    def _load_memory(self) -> Dict[str, Any]:
        """Carrega memoria do disco. Se nao existir, cria vazia."""
        if os.path.exists(self.memory_file):
            try:
                with open(self.memory_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    logger.info(f"[LEARNING] Memoria carregada: {os.path.getsize(self.memory_file)} bytes")
                    return data
            except (json.JSONDecodeError, IOError) as e:
                logger.warning(f"[LEARNING] Erro ao carregar memoria: {e}. Criando nova.")
                # Backup do arquivo corrompido
                backup_path = self.memory_file + ".bak"
                try:
                    os.rename(self.memory_file, backup_path)
                except Exception:
                    pass
        
        return self._create_empty_memory()

    def _create_empty_memory(self) -> Dict[str, Any]:
        """Cria estrutura de memoria vazia."""
        return {
            "version": self.MEMORY_VERSION,
            "created_at": datetime.now().isoformat(),
            "total_sessions": 0,
            "total_clients_processed": 0,
            "total_clients_success": 0,
            
            # POPUP MEMORY: {popup_text_hash: {strategy, success_count, fail_count, last_seen}}
            "popups": {},
            
            # SCREEN MEMORY: {screen_signature: {action, success_count, fail_count}}
            "screens": {},
            
            # ERROR MEMORY: {error_type: {count, last_seen, recovery_strategy, recovery_success_rate}}
            "errors": {},
            
            # TIMING MEMORY: {action_name: {avg_time, min_time, max_time, count}}
            "timings": {},
            
            # STRATEGY SCORES: {strategy_name: {success, failure, score}}
            "strategies": {},
            
            # CLIENT PATTERNS: {status_type: count}
            "client_patterns": {},
            
            # PORTAL STATE MEMORY: {url_pattern: {expected_next_action, success_rate}}
            "portal_states": {},
            
            # SELECTOR MEMORY: {action: {selector: {success_count, fail_count}}}
            "selectors": {},
            
            # SESSION HISTORY: lista das ultimas 50 sessoes
            "session_history": [],
        }

    def save(self):
        """Salva memoria no disco. Thread-safe."""
        try:
            self.memory["last_saved"] = datetime.now().isoformat()
            
            # Escrever em arquivo temporario primeiro (atomic write)
            tmp_file = self.memory_file + ".tmp"
            with open(tmp_file, "w", encoding="utf-8") as f:
                json.dump(self.memory, f, ensure_ascii=False, indent=2, default=str)
            
            # Renomear (atomic em NTFS e ext4)
            os.replace(tmp_file, self.memory_file)
        except Exception as e:
            logger.error(f"[LEARNING] Erro ao salvar memoria: {e}")

    def _count_total_experiences(self) -> int:
        """Conta total de experiencias armazenadas."""
        total = 0
        total += len(self.memory.get("popups", {}))
        total += len(self.memory.get("screens", {}))
        total += len(self.memory.get("errors", {}))
        total += len(self.memory.get("strategies", {}))
        total += len(self.memory.get("selectors", {}))
        return total

    # =========================================================================
    # POPUP LEARNING - Aprende como fechar cada popup
    # =========================================================================

    def learn_popup(self, popup_text: str, strategy: str, success: bool,
                    button_clicked: str = "", time_ms: int = 0):
        """Registra experiencia com um popup.
        
        Args:
            popup_text: Texto do popup (ou hash identificador)
            strategy: Nome da estrategia usada (ex: 'js_close', 'click_ok', 'beneficios_select')
            success: Se a estrategia funcionou
            button_clicked: Qual botao foi clicado
            time_ms: Tempo gasto em milissegundos
        """
        popups = self.memory.setdefault("popups", {})
        
        # Normalizar chave (primeiros 100 chars do texto)
        key = popup_text[:100].strip().lower().replace("\n", " ")
        
        if key not in popups:
            popups[key] = {
                "first_seen": datetime.now().isoformat(),
                "strategies": {},
                "total_seen": 0,
                "total_closed": 0,
                "best_strategy": None,
                "best_button": None,
            }
        
        entry = popups[key]
        entry["total_seen"] += 1
        entry["last_seen"] = datetime.now().isoformat()
        
        if success:
            entry["total_closed"] += 1
        
        # Registrar estrategia
        strats = entry.setdefault("strategies", {})
        if strategy not in strats:
            strats[strategy] = {"success": 0, "failure": 0, "avg_time_ms": 0}
        
        strat = strats[strategy]
        if success:
            strat["success"] += 1
            if button_clicked:
                entry["best_button"] = button_clicked
        else:
            strat["failure"] += 1
        
        # Atualizar tempo medio
        if time_ms > 0:
            n = strat["success"] + strat["failure"]
            strat["avg_time_ms"] = int(
                (strat["avg_time_ms"] * (n - 1) + time_ms) / n
            )
        
        # Determinar melhor estrategia
        best_score = -1
        best_name = None
        for sname, sdata in strats.items():
            total = sdata["success"] + sdata["failure"]
            if total > 0:
                score = sdata["success"] / total
                if score > best_score:
                    best_score = score
                    best_name = sname
        entry["best_strategy"] = best_name
        
        # Auto-save a cada 5 popups
        if entry["total_seen"] % 5 == 0:
            self.save()
        
        logger.info(
            f"[LEARNING] Popup '{key[:40]}...' → {strategy} "
            f"{'OK' if success else 'FALHOU'} "
            f"(score: {entry['total_closed']}/{entry['total_seen']})"
        )

    def get_best_popup_strategy(self, popup_text: str) -> Optional[Dict[str, Any]]:
        """Retorna a melhor estrategia conhecida para um popup.
        
        Returns:
            Dict com {strategy, button, confidence} ou None se nunca visto
        """
        popups = self.memory.get("popups", {})
        key = popup_text[:100].strip().lower().replace("\n", " ")
        
        if key in popups:
            entry = popups[key]
            best = entry.get("best_strategy")
            if best and entry["total_closed"] > 0:
                confidence = entry["total_closed"] / max(entry["total_seen"], 1)
                return {
                    "strategy": best,
                    "button": entry.get("best_button", ""),
                    "confidence": confidence,
                    "times_seen": entry["total_seen"],
                    "times_closed": entry["total_closed"],
                }
        
        return None

    # =========================================================================
    # ERROR LEARNING - Aprende a evitar e recuperar de erros
    # =========================================================================

    def learn_error(self, error_type: str, context: str, recovery_action: str,
                    recovery_success: bool):
        """Registra um erro e como foi (ou nao) recuperado.
        
        Args:
            error_type: Tipo do erro (ex: 'timeout_simular', 'no_client_loaded', 'session_expired')
            context: Contexto onde ocorreu (ex: 'process_current_client', 'select_balde')
            recovery_action: Acao de recovery tentada (ex: 'reload_page', 'reselect_balde', 'relogin')
            recovery_success: Se o recovery funcionou
        """
        errors = self.memory.setdefault("errors", {})
        
        if error_type not in errors:
            errors[error_type] = {
                "first_seen": datetime.now().isoformat(),
                "total_count": 0,
                "contexts": {},
                "recoveries": {},
                "best_recovery": None,
            }
        
        entry = errors[error_type]
        entry["total_count"] += 1
        entry["last_seen"] = datetime.now().isoformat()
        
        # Contexto
        contexts = entry.setdefault("contexts", {})
        contexts[context] = contexts.get(context, 0) + 1
        
        # Recovery
        recoveries = entry.setdefault("recoveries", {})
        if recovery_action not in recoveries:
            recoveries[recovery_action] = {"success": 0, "failure": 0}
        
        if recovery_success:
            recoveries[recovery_action]["success"] += 1
        else:
            recoveries[recovery_action]["failure"] += 1
        
        # Melhor recovery
        best_score = -1
        best_name = None
        for rname, rdata in recoveries.items():
            total = rdata["success"] + rdata["failure"]
            if total > 0:
                score = rdata["success"] / total
                if score > best_score or (score == best_score and total > 
                    (recoveries.get(best_name, {}).get("success", 0) + 
                     recoveries.get(best_name, {}).get("failure", 0))):
                    best_score = score
                    best_name = rname
        entry["best_recovery"] = best_name
        
        logger.info(
            f"[LEARNING] Erro '{error_type}' em '{context}' → "
            f"recovery '{recovery_action}' {'OK' if recovery_success else 'FALHOU'}"
        )

    def get_best_recovery(self, error_type: str) -> Optional[Dict[str, Any]]:
        """Retorna a melhor estrategia de recovery para um tipo de erro."""
        errors = self.memory.get("errors", {})
        
        if error_type in errors:
            entry = errors[error_type]
            best = entry.get("best_recovery")
            if best:
                rec = entry["recoveries"].get(best, {})
                total = rec.get("success", 0) + rec.get("failure", 0)
                confidence = rec.get("success", 0) / max(total, 1)
                return {
                    "action": best,
                    "confidence": confidence,
                    "total_errors": entry["total_count"],
                    "total_attempts": total,
                }
        
        return None

    # =========================================================================
    # SELECTOR LEARNING - Aprende quais seletores funcionam
    # =========================================================================

    def learn_selector(self, action: str, selector: str, success: bool):
        """Registra se um seletor CSS/XPath funcionou ou nao.
        
        Args:
            action: Acao sendo tentada (ex: 'click_simular', 'click_desistir')
            selector: Seletor CSS usado
            success: Se funcionou
        """
        selectors = self.memory.setdefault("selectors", {})
        
        if action not in selectors:
            selectors[action] = {}
        
        if selector not in selectors[action]:
            selectors[action][selector] = {"success": 0, "failure": 0}
        
        if success:
            selectors[action][selector]["success"] += 1
        else:
            selectors[action][selector]["failure"] += 1

    def get_best_selectors(self, action: str, top_n: int = 5) -> List[str]:
        """Retorna os melhores seletores para uma acao, ordenados por taxa de sucesso.
        
        Returns:
            Lista de seletores ordenados do melhor pro pior
        """
        selectors = self.memory.get("selectors", {}).get(action, {})
        
        if not selectors:
            return []
        
        scored = []
        for sel, data in selectors.items():
            total = data["success"] + data["failure"]
            if total > 0:
                score = data["success"] / total
                scored.append((sel, score, total))
        
        # Ordenar: score DESC, total DESC
        scored.sort(key=lambda x: (x[1], x[2]), reverse=True)
        return [s[0] for s in scored[:top_n]]

    # =========================================================================
    # TIMING LEARNING - Aprende tempos ideais
    # =========================================================================

    def learn_timing(self, action: str, time_seconds: float):
        """Registra tempo gasto em uma acao."""
        timings = self.memory.setdefault("timings", {})
        
        if action not in timings:
            timings[action] = {
                "count": 0,
                "total_seconds": 0,
                "min_seconds": float("inf"),
                "max_seconds": 0,
                "avg_seconds": 0,
            }
        
        t = timings[action]
        t["count"] += 1
        t["total_seconds"] += time_seconds
        t["min_seconds"] = min(t["min_seconds"], time_seconds)
        t["max_seconds"] = max(t["max_seconds"], time_seconds)
        t["avg_seconds"] = t["total_seconds"] / t["count"]

    def get_expected_time(self, action: str) -> Optional[float]:
        """Retorna o tempo medio esperado para uma acao (em segundos)."""
        timings = self.memory.get("timings", {})
        if action in timings:
            return timings[action]["avg_seconds"]
        return None

    # =========================================================================
    # STRATEGY LEARNING - Aprende quais estrategias globais funcionam
    # =========================================================================

    def learn_strategy(self, name: str, success: bool, context: str = ""):
        """Registra resultado de uma estrategia global."""
        strategies = self.memory.setdefault("strategies", {})
        
        if name not in strategies:
            strategies[name] = {
                "success": 0,
                "failure": 0,
                "score": 0.5,
                "contexts": {},
            }
        
        s = strategies[name]
        if success:
            s["success"] += 1
        else:
            s["failure"] += 1
        
        total = s["success"] + s["failure"]
        s["score"] = s["success"] / max(total, 1)
        
        if context:
            ctx_key = str(context) if not isinstance(context, str) else context
            s["contexts"][ctx_key] = s["contexts"].get(ctx_key, 0) + 1

    def get_strategy_score(self, name: str) -> float:
        """Retorna score de uma estrategia (0.0 a 1.0). Default 0.5 se desconhecida."""
        strategies = self.memory.get("strategies", {})
        if name in strategies:
            return strategies[name].get("score", 0.5)
        return 0.5

    # =========================================================================
    # CLIENT PATTERN LEARNING
    # =========================================================================

    def learn_client_result(self, cpf: str, status: str, num_products: int,
                            duration_seconds: float, had_popup: bool = False):
        """Registra resultado do processamento de um cliente."""
        patterns = self.memory.setdefault("client_patterns", {})
        patterns[status] = patterns.get(status, 0) + 1
        
        # Stats gerais
        self.memory["total_clients_processed"] = self.memory.get("total_clients_processed", 0) + 1
        if status == "simulated":
            self.memory["total_clients_success"] = self.memory.get("total_clients_success", 0) + 1
            self._session_successes += 1
        elif status == "error":
            self._session_failures += 1
        
        # Timing
        self.learn_timing("process_client", duration_seconds)
        
        if had_popup:
            self.learn_timing("process_client_with_popup", duration_seconds)

    # =========================================================================
    # PORTAL STATE LEARNING
    # =========================================================================

    def learn_portal_state(self, url_pattern: str, page_text_keywords: List[str],
                           action_taken: str, success: bool):
        """Aprende sobre estados do portal e acoes correspondentes."""
        states = self.memory.setdefault("portal_states", {})
        
        key = url_pattern + "|" + ",".join(page_text_keywords[:5])
        
        if key not in states:
            states[key] = {
                "actions": {},
                "first_seen": datetime.now().isoformat(),
            }
        
        actions = states[key].setdefault("actions", {})
        if action_taken not in actions:
            actions[action_taken] = {"success": 0, "failure": 0}
        
        if success:
            actions[action_taken]["success"] += 1
        else:
            actions[action_taken]["failure"] += 1

    def suggest_action_for_state(self, url_pattern: str, 
                                  page_text_keywords: List[str]) -> Optional[str]:
        """Sugere a melhor acao para um estado do portal."""
        states = self.memory.get("portal_states", {})
        key = url_pattern + "|" + ",".join(page_text_keywords[:5])
        
        if key in states:
            actions = states[key].get("actions", {})
            best_score = -1
            best_action = None
            for aname, adata in actions.items():
                total = adata["success"] + adata["failure"]
                if total > 0:
                    score = adata["success"] / total
                    if score > best_score:
                        best_score = score
                        best_action = aname
            
            if best_action and best_score > 0.3:  # Minimo 30% de sucesso
                return best_action
        
        return None

    # =========================================================================
    # SESSION MANAGEMENT
    # =========================================================================

    def start_session(self):
        """Inicia uma nova sessao de aprendizado."""
        self._session_start = datetime.now()
        self._session_successes = 0
        self._session_failures = 0
        self.memory["total_sessions"] = self.memory.get("total_sessions", 0) + 1
        
        logger.info(
            f"[LEARNING] Sessao #{self.memory['total_sessions']} iniciada | "
            f"Total experiencias: {self._count_total_experiences()}"
        )

    def end_session(self, summary: Dict[str, Any] = None):
        """Finaliza sessao e salva tudo."""
        duration = (datetime.now() - self._session_start).total_seconds()
        
        session_record = {
            "date": datetime.now().isoformat(),
            "duration_seconds": duration,
            "successes": self._session_successes,
            "failures": self._session_failures,
        }
        
        if summary:
            session_record.update({
                "total_processed": summary.get("total_processed", 0),
                "vision_calls": summary.get("vision_calls", 0),
            })
        
        # Manter ultimas 50 sessoes
        history = self.memory.setdefault("session_history", [])
        history.append(session_record)
        if len(history) > 50:
            self.memory["session_history"] = history[-50:]
        
        self.save()
        
        logger.info(
            f"[LEARNING] Sessao finalizada: {self._session_successes} sucesso, "
            f"{self._session_failures} falhas, {duration:.0f}s"
        )
        logger.info(
            f"[LEARNING] Total acumulado: {self.memory.get('total_clients_processed', 0)} clientes, "
            f"{self.memory.get('total_sessions', 0)} sessoes"
        )

    # =========================================================================
    # INTELLIGENCE - Decisoes inteligentes baseadas no aprendizado
    # =========================================================================

    def should_use_vision(self, context: str) -> bool:
        """Decide se deve usar Vision AI com base no historico.
        
        Se o contexto sempre resolve com regras, economiza Vision API.
        Se o contexto frequentemente falha sem Vision, usa.
        """
        strategies = self.memory.get("strategies", {})
        
        # Se ja resolveu sem vision neste contexto muitas vezes
        no_vision_key = f"no_vision_{context}"
        with_vision_key = f"with_vision_{context}"
        
        no_vision = strategies.get(no_vision_key, {})
        with_vision = strategies.get(with_vision_key, {})
        
        # Se sem vision tem >80% sucesso com >10 tentativas, economizar
        nv_total = no_vision.get("success", 0) + no_vision.get("failure", 0)
        if nv_total >= 10 and no_vision.get("score", 0) > 0.8:
            return False
        
        # Se com vision tem >90% sucesso, sempre usar
        wv_total = with_vision.get("success", 0) + with_vision.get("failure", 0)
        if wv_total >= 5 and with_vision.get("score", 0) > 0.9:
            return True
        
        # Default: usar vision (melhor seguro que arrependido)
        return True

    def get_optimal_wait_time(self, action: str, default_seconds: float = 3.0) -> float:
        """Retorna o tempo de espera otimo baseado no historico."""
        timing = self.memory.get("timings", {}).get(action, {})
        
        if timing.get("count", 0) >= 5:
            # Usar media + 20% de margem
            avg = timing["avg_seconds"]
            return min(avg * 1.2, 30.0)  # Cap de 30s
        
        return default_seconds

    def get_intelligence_summary(self) -> str:
        """Retorna resumo da inteligencia atual do agente."""
        total_exp = self._count_total_experiences()
        total_clients = self.memory.get("total_clients_processed", 0)
        total_success = self.memory.get("total_clients_success", 0)
        total_sessions = self.memory.get("total_sessions", 0)
        success_rate = (total_success / max(total_clients, 1)) * 100
        
        popups_known = len(self.memory.get("popups", {}))
        errors_known = len(self.memory.get("errors", {}))
        selectors_known = sum(
            len(v) for v in self.memory.get("selectors", {}).values()
        )
        
        return (
            f"[BRAIN] Sessoes: {total_sessions} | "
            f"Clientes: {total_clients} ({success_rate:.0f}% sucesso) | "
            f"Popups conhecidos: {popups_known} | "
            f"Erros mapeados: {errors_known} | "
            f"Seletores testados: {selectors_known} | "
            f"Total experiencias: {total_exp}"
        )
