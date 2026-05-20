import 'dart:async';
import 'dart:math';
import 'package:flutter/foundation.dart';
import '../models/lead_model.dart';
import '../models/agent_state.dart';
import '../models/rule_model.dart';

enum AgentMode { stopped, supervised, autonomous }

extension AgentModeX on AgentMode {
  String get label => switch (this) {
    AgentMode.stopped => 'Parado',
    AgentMode.supervised => 'Supervisionado',
    AgentMode.autonomous => 'Autonomo',
  };
}

class AgentStats {
  int totalProcessed;
  int successCount;
  int errorCount;
  int noOfferCount;
  int humanReviewCount;
  double totalValueFound;
  DateTime? startedAt;
  Duration totalRuntime;

  AgentStats({
    this.totalProcessed = 0,
    this.successCount = 0,
    this.errorCount = 0,
    this.noOfferCount = 0,
    this.humanReviewCount = 0,
    this.totalValueFound = 0,
    this.startedAt,
    this.totalRuntime = Duration.zero,
  });

  double get successRate =>
      totalProcessed > 0 ? (successCount / totalProcessed) * 100 : 0;
}

class AgentProvider extends ChangeNotifier {
  AgentState _currentState = AgentState.idle;
  AgentMode _mode = AgentMode.stopped;
  final List<LeadModel> _leadQueue = [];
  final List<LeadModel> _processedLeads = [];
  final List<LogEntry> _globalLogs = [];
  final List<RuleModel> _rules = [];
  final AgentStats _stats = AgentStats();
  LeadModel? _currentLead;
  Timer? _simulationTimer;
  bool _isPaused = false;
  bool _awaitingApproval = false;
  String _pendingAction = '';

  // Getters
  AgentState get currentState => _currentState;
  AgentMode get mode => _mode;
  List<LeadModel> get leadQueue => List.unmodifiable(_leadQueue);
  List<LeadModel> get processedLeads => List.unmodifiable(_processedLeads);
  List<LogEntry> get globalLogs => List.unmodifiable(_globalLogs);
  List<RuleModel> get rules => List.unmodifiable(_rules);
  AgentStats get stats => _stats;
  LeadModel? get currentLead => _currentLead;
  bool get isPaused => _isPaused;
  bool get isRunning => _mode != AgentMode.stopped && !_isPaused;
  bool get awaitingApproval => _awaitingApproval;
  String get pendingAction => _pendingAction;
  int get queueLength => _leadQueue.length;

  AgentProvider() {
    _initializeRules();
    _loadSampleData();
  }

  void _initializeRules() {
    _rules.addAll([
      RuleModel(
        id: 'r1',
        name: 'Pop-up de Confirmacao',
        description: 'Quando aparece pop-up "Deseja continuar?", clicar em Sim',
        triggerPattern: 'deseja continuar',
        action: RuleAction.continueFlow,
        priority: 10,
      ),
      RuleModel(
        id: 'r2',
        name: 'Sessao Expirada',
        description: 'Quando sessao expira, fazer login novamente',
        triggerPattern: 'sessao expirada|session expired|timeout',
        action: RuleAction.retry,
        priority: 9,
      ),
      RuleModel(
        id: 'r3',
        name: 'CPF Nao Encontrado',
        description: 'Quando CPF nao e encontrado no sistema principal',
        triggerPattern: 'cpf nao encontrado|cliente nao localizado',
        action: RuleAction.consultAuxSystem,
        priority: 8,
      ),
      RuleModel(
        id: 'r4',
        name: 'Sem Margem Disponivel',
        description: 'Quando cliente nao tem valor/margem disponivel',
        triggerPattern: 'sem margem|valor indisponivel|sem oferta',
        action: RuleAction.markNoOffer,
        priority: 7,
      ),
      RuleModel(
        id: 'r5',
        name: 'Dados Divergentes',
        description: 'Quando dados do cliente divergem entre sistemas',
        triggerPattern: 'divergencia|dados inconsistentes|nao confere',
        action: RuleAction.sendToReview,
        priority: 9,
      ),
      RuleModel(
        id: 'r6',
        name: 'Erro de Sistema',
        description: 'Erro generico do sistema, capturar tela e parar',
        triggerPattern: 'erro interno|erro inesperado|falha no sistema',
        action: RuleAction.stopAndLog,
        priority: 10,
      ),
      RuleModel(
        id: 'r7',
        name: 'Pop-up Desconhecido',
        description: 'Pop-up nao reconhecido - captura tela e envia para revisao',
        triggerPattern: '__UNKNOWN_POPUP__',
        action: RuleAction.takeScreenshot,
        priority: 1,
      ),
      RuleModel(
        id: 'r8',
        name: 'Cadastro Incompleto',
        description: 'Quando faltam dados obrigatorios no cadastro',
        triggerPattern: 'campo obrigatorio|dados incompletos|preencha',
        action: RuleAction.consultAuxSystem,
        priority: 8,
      ),
    ]);
  }

  void _loadSampleData() {
    final names = [
      'Maria Silva', 'Joao Santos', 'Ana Oliveira', 'Carlos Souza',
      'Fernanda Lima', 'Pedro Costa', 'Juliana Pereira', 'Roberto Alves',
      'Camila Rodrigues', 'Lucas Ferreira', 'Beatriz Gomes', 'Rafael Dias',
      'Patricia Mendes', 'Thiago Barbosa', 'Larissa Carvalho',
    ];
    final random = Random(42);
    for (int i = 0; i < names.length; i++) {
      final cpf = '${random.nextInt(900) + 100}.${random.nextInt(900) + 100}.${random.nextInt(900) + 100}-${random.nextInt(90) + 10}';
      _leadQueue.add(LeadModel(
        id: 'LEAD-${(i + 1).toString().padLeft(4, '0')}',
        name: names[i],
        cpf: cpf,
        phone: '(${random.nextInt(90) + 10}) 9${random.nextInt(9000) + 1000}-${random.nextInt(9000) + 1000}',
        email: '${names[i].toLowerCase().replaceAll(' ', '.')}@email.com',
      ));
    }
  }

  // ---- Controles do Agente ----

  void startAgent(AgentMode selectedMode) {
    _mode = selectedMode;
    _stats.startedAt = DateTime.now();
    _addLog(LogLevel.info, 'Agente iniciado em modo ${selectedMode.label}');
    _setState(AgentState.idle);
    _processNextLead();
    notifyListeners();
  }

  void stopAgent() {
    _simulationTimer?.cancel();
    _mode = AgentMode.stopped;
    _setState(AgentState.stopped);
    _addLog(LogLevel.warning, 'Agente parado pelo operador');
    notifyListeners();
  }

  void pauseAgent() {
    _isPaused = true;
    _simulationTimer?.cancel();
    _addLog(LogLevel.warning, 'Agente pausado');
    notifyListeners();
  }

  void resumeAgent() {
    _isPaused = false;
    _addLog(LogLevel.info, 'Agente retomado');
    if (_currentLead != null) {
      _continueProcessing();
    } else {
      _processNextLead();
    }
    notifyListeners();
  }

  void approveAction() {
    _awaitingApproval = false;
    _addLog(LogLevel.success, 'Acao aprovada pelo operador: $_pendingAction');
    _pendingAction = '';
    _continueProcessing();
    notifyListeners();
  }

  void rejectAction() {
    _awaitingApproval = false;
    _addLog(LogLevel.warning, 'Acao rejeitada pelo operador: $_pendingAction');
    _pendingAction = '';
    _currentLead?.status = LeadStatus.humanReview;
    _currentLead?.needsHumanReview = true;
    _finalizeLead();
    notifyListeners();
  }

  void addLeadManually(LeadModel lead) {
    _leadQueue.add(lead);
    _addLog(LogLevel.info, 'Lead adicionado manualmente: ${lead.name}');
    notifyListeners();
  }

  void toggleRule(String ruleId) {
    final rule = _rules.firstWhere((r) => r.id == ruleId);
    rule.isActive = !rule.isActive;
    _addLog(
      LogLevel.info,
      'Regra "${rule.name}" ${rule.isActive ? "ativada" : "desativada"}',
    );
    notifyListeners();
  }

  // ---- Maquina de Estados (Simulacao) ----

  void _setState(AgentState newState) {
    _currentState = newState;
    if (_currentLead != null) {
      _currentLead!.currentState = newState.label;
      _currentLead!.updatedAt = DateTime.now();
    }
    notifyListeners();
  }

  void _processNextLead() {
    if (_mode == AgentMode.stopped || _isPaused) return;
    if (_leadQueue.isEmpty) {
      _addLog(LogLevel.info, 'Fila de leads vazia. Agente aguardando.');
      _setState(AgentState.idle);
      return;
    }

    _currentLead = _leadQueue.removeAt(0);
    _currentLead!.status = LeadStatus.processing;
    _addLog(LogLevel.info,
        'Iniciando processamento: ${_currentLead!.name} (${_currentLead!.cpf})');
    _setState(AgentState.readingLead);
    _simulateStateMachine();
  }

  void _simulateStateMachine() {
    if (_mode == AgentMode.stopped || _isPaused) return;

    final random = Random();
    final stateSequence = <_SimStep>[
      _SimStep(AgentState.loggingInMainSystem, 1500, 'Acessando sistema principal...'),
      _SimStep(AgentState.fillingForm, 2000, 'Preenchendo dados do cadastro...'),
      _SimStep(AgentState.checkingPopup, 1000, 'Verificando se ha pop-ups...'),
    ];

    // Simular cenario aleatorio
    final scenario = random.nextInt(100);
    if (scenario < 15) {
      // Cenario: precisa consultar sistema auxiliar
      stateSequence.addAll([
        _SimStep(AgentState.interpretingScreen, 1200,
            'IA detectou: "Dados incompletos - falta endereco"'),
        _SimStep(AgentState.consultingAuxSystem, 1500,
            'Acessando sistema auxiliar para buscar dados...'),
        _SimStep(AgentState.fetchingClientData, 2000,
            'Dados do cliente encontrados no sistema auxiliar'),
        _SimStep(AgentState.returningToMain, 1000,
            'Retornando ao sistema principal com dados completos'),
        _SimStep(AgentState.fillingForm, 1500,
            'Completando cadastro com dados obtidos'),
      ]);
    } else if (scenario < 25) {
      // Cenario: pop-up conhecido
      stateSequence.add(
        _SimStep(AgentState.interpretingScreen, 1200,
            'IA identificou pop-up: "Deseja continuar?" -> Regra: Clicar Sim'),
      );
    } else if (scenario < 35) {
      // Cenario: pop-up desconhecido
      stateSequence.addAll([
        _SimStep(AgentState.interpretingScreen, 1200,
            'IA detectou pop-up DESCONHECIDO!'),
        _SimStep(AgentState.takingScreenshot, 800,
            'Capturando screenshot do pop-up'),
        _SimStep(AgentState.sendingToReview, 500,
            'Enviando para revisao humana'),
      ]);
    }

    if (scenario < 35 && scenario >= 25) {
      // Finalizar como erro/revisao
      stateSequence.add(
        _SimStep(AgentState.finalizingLead, 500, 'Lead enviado para revisao humana'),
      );
    } else if (scenario < 45) {
      // Sem oferta
      stateSequence.addAll([
        _SimStep(AgentState.runningSimulation, 2000, 'Executando simulacao de valores...'),
        _SimStep(AgentState.readingResult, 1000, 'IA leu resultado: "Sem margem disponivel"'),
        _SimStep(AgentState.markingNoOffer, 500, 'Marcando lead como sem oferta'),
        _SimStep(AgentState.finalizingLead, 500, 'Lead finalizado - sem oferta'),
      ]);
    } else {
      // Sucesso
      final value = (random.nextDouble() * 15000 + 500).roundToDouble();
      stateSequence.addAll([
        _SimStep(AgentState.runningSimulation, 2500, 'Executando simulacao de valores...'),
        _SimStep(AgentState.readingResult, 1200,
            'IA leu resultado: Valor disponivel R\$ ${value.toStringAsFixed(2)}'),
        _SimStep(AgentState.copyingValue, 800,
            'Copiando valor R\$ ${value.toStringAsFixed(2)}'),
        _SimStep(AgentState.registeringValue, 1500,
            'Registrando valor no sistema operacional'),
        _SimStep(AgentState.savingLog, 500, 'Salvando log e screenshot'),
        _SimStep(AgentState.finalizingLead, 500,
            'Lead concluido com sucesso! Valor: R\$ ${value.toStringAsFixed(2)}'),
      ]);
    }

    _executeSteps(stateSequence, 0, scenario);
  }

  void _executeSteps(List<_SimStep> steps, int index, int scenario) {
    if (_mode == AgentMode.stopped || _isPaused) return;
    if (index >= steps.length) {
      _finalizeLead(scenario: scenario);
      return;
    }

    final step = steps[index];
    _setState(step.state);
    _addLog(
      step.state.isTerminal ? LogLevel.warning : LogLevel.info,
      step.message,
    );

    // Se modo supervisionado e acao critica, pedir aprovacao
    if (_mode == AgentMode.supervised && _isCriticalState(step.state)) {
      _awaitingApproval = true;
      _pendingAction = step.message;
      _addLog(LogLevel.warning, 'AGUARDANDO APROVACAO: ${step.message}');
      notifyListeners();
      return;
    }

    _simulationTimer = Timer(Duration(milliseconds: step.delayMs), () {
      _executeSteps(steps, index + 1, scenario);
    });
  }

  void _continueProcessing() {
    // Resumir a partir da proxima etapa
    _simulateStateMachine();
  }

  bool _isCriticalState(AgentState state) => switch (state) {
    AgentState.registeringValue ||
    AgentState.copyingValue ||
    AgentState.sendingToReview => true,
    _ => false,
  };

  void _finalizeLead({int? scenario}) {
    if (_currentLead == null) return;

    final random = Random();
    scenario ??= random.nextInt(100);

    if (scenario >= 25 && scenario < 35) {
      _currentLead!.status = LeadStatus.humanReview;
      _currentLead!.needsHumanReview = true;
      _stats.humanReviewCount++;
      _addLog(LogLevel.warning,
          'LEAD ${_currentLead!.id}: Enviado para revisao humana');
    } else if (scenario >= 35 && scenario < 45) {
      _currentLead!.status = LeadStatus.noOffer;
      _stats.noOfferCount++;
      _addLog(LogLevel.info,
          'LEAD ${_currentLead!.id}: Sem oferta disponivel');
    } else if (scenario >= 45) {
      _currentLead!.status = LeadStatus.completed;
      _currentLead!.availableValue =
          (random.nextDouble() * 15000 + 500).roundToDouble();
      _stats.successCount++;
      _stats.totalValueFound += _currentLead!.availableValue!;
      _addLog(LogLevel.success,
          'LEAD ${_currentLead!.id}: Concluido - R\$ ${_currentLead!.availableValue!.toStringAsFixed(2)}');
    } else {
      _currentLead!.status = LeadStatus.error;
      _currentLead!.errorMessage = 'Pop-up desconhecido detectado';
      _stats.errorCount++;
      _addLog(LogLevel.error,
          'LEAD ${_currentLead!.id}: Erro - ${_currentLead!.errorMessage}');
    }

    _stats.totalProcessed++;
    _processedLeads.insert(0, _currentLead!);
    _currentLead = null;
    _setState(AgentState.idle);
    notifyListeners();

    // Processar proximo lead apos delay
    Timer(const Duration(seconds: 2), () {
      _processNextLead();
    });
  }

  void _addLog(LogLevel level, String message) {
    _globalLogs.insert(
      0,
      LogEntry(level: level, message: message, state: _currentState.label),
    );
    // Limitar logs em memoria
    if (_globalLogs.length > 500) {
      _globalLogs.removeRange(500, _globalLogs.length);
    }
  }

  @override
  void dispose() {
    _simulationTimer?.cancel();
    super.dispose();
  }
}

class _SimStep {
  final AgentState state;
  final int delayMs;
  final String message;
  _SimStep(this.state, this.delayMs, this.message);
}
