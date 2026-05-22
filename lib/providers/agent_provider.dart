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

/// Estatisticas do modulo de IA/Visao (GPT-4o Vision)
class VisionStats {
  int apiCalls;
  int totalTokens;
  double estimatedCost;
  int screenshotsAnalyzed;
  int popupsDetected;
  int productsExtracted;
  DateTime? lastCallAt;

  VisionStats({
    this.apiCalls = 0,
    this.totalTokens = 0,
    this.estimatedCost = 0.0,
    this.screenshotsAnalyzed = 0,
    this.popupsDetected = 0,
    this.productsExtracted = 0,
    this.lastCallAt,
  });
}

/// Status dos modulos Python do agente
class ModuleStatus {
  final String name;
  final String version;
  final bool isReady;
  final String description;
  final int itemCount;

  const ModuleStatus({
    required this.name,
    required this.version,
    required this.isReady,
    required this.description,
    this.itemCount = 0,
  });
}

class AgentProvider extends ChangeNotifier {
  AgentState _currentState = AgentState.idle;
  AgentMode _mode = AgentMode.stopped;
  final List<LeadModel> _leadQueue = [];
  final List<LeadModel> _processedLeads = [];
  final List<LogEntry> _globalLogs = [];
  final List<RuleModel> _rules = [];
  final AgentStats _stats = AgentStats();
  final VisionStats _visionStats = VisionStats();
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
  VisionStats get visionStats => _visionStats;
  LeadModel? get currentLead => _currentLead;
  bool get isPaused => _isPaused;
  bool get isRunning => _mode != AgentMode.stopped && !_isPaused;
  bool get awaitingApproval => _awaitingApproval;
  String get pendingAction => _pendingAction;
  int get queueLength => _leadQueue.length;

  // Contadores de regras
  int get genericRulesCount => _rules.where((r) => !r.isBmgRule).length;
  int get bmgRulesCount => _rules.where((r) => r.isBmgRule).length;
  int get activeRulesCount => _rules.where((r) => r.isActive).length;

  // Status dos modulos Python
  List<ModuleStatus> get moduleStatuses => [
    const ModuleStatus(
      name: 'VisionModule',
      version: '2.0',
      isReady: true,
      description: 'GPT-4o Vision - 6 prompts BMG',
      itemCount: 6,
    ),
    const ModuleStatus(
      name: 'RuleEngine',
      version: '2.0',
      isReady: true,
      description: '20 regras (9 genericas + 11 BMG)',
      itemCount: 20,
    ),
    const ModuleStatus(
      name: 'AntiDetection',
      version: '1.0',
      isReady: true,
      description: 'Bezier mouse, fingerprint evasion',
    ),
    const ModuleStatus(
      name: 'BMGFlowExecutor',
      version: '2.0',
      isReady: true,
      description: 'Fluxo completo portal BMG',
    ),
    const ModuleStatus(
      name: 'ExcelManager',
      version: '1.0',
      isReady: true,
      description: 'BALDES.xlsx - 11 colunas (A-K)',
      itemCount: 11,
    ),
    const ModuleStatus(
      name: 'StateMachine',
      version: '1.0',
      isReady: true,
      description: '21 estados FSM + ciclo OODA',
      itemCount: 21,
    ),
    const ModuleStatus(
      name: 'AgentLogger',
      version: '1.0',
      isReady: true,
      description: 'Logs por lead + sessao',
    ),
    const ModuleStatus(
      name: 'LoginExecutor',
      version: '1.0',
      isReady: true,
      description: 'Login BMG 10 etapas + CAS',
    ),
  ];

  AgentProvider() {
    _initializeRules();
    _loadSampleData();
  }

  void _initializeRules() {
    // --- 9 Regras Genericas (R001-R008 + R009 golden rule) ---
    _rules.addAll([
      RuleModel(
        id: 'R001',
        name: 'Pop-up de Confirmacao',
        description: 'Quando aparece pop-up "Deseja continuar?", clicar em Sim',
        triggerPattern: 'deseja continuar',
        action: RuleAction.continueFlow,
        priority: 10,
      ),
      RuleModel(
        id: 'R002',
        name: 'Sessao Expirada',
        description: 'Quando sessao expira, fazer login novamente',
        triggerPattern: 'sessao expirada|session expired|timeout',
        action: RuleAction.retry,
        priority: 9,
      ),
      RuleModel(
        id: 'R003',
        name: 'CPF Nao Encontrado',
        description: 'Quando CPF nao e encontrado no sistema principal',
        triggerPattern: 'cpf nao encontrado|cliente nao localizado',
        action: RuleAction.consultAuxSystem,
        priority: 8,
      ),
      RuleModel(
        id: 'R004',
        name: 'Sem Margem Disponivel',
        description: 'Quando cliente nao tem valor/margem disponivel',
        triggerPattern: 'sem margem|valor indisponivel|sem oferta',
        action: RuleAction.markNoOffer,
        priority: 7,
      ),
      RuleModel(
        id: 'R005',
        name: 'Dados Divergentes',
        description: 'Quando dados do cliente divergem entre sistemas',
        triggerPattern: 'divergencia|dados inconsistentes|nao confere',
        action: RuleAction.sendToReview,
        priority: 9,
      ),
      RuleModel(
        id: 'R006',
        name: 'Erro de Sistema',
        description: 'Erro generico do sistema, capturar tela e parar',
        triggerPattern: 'erro interno|erro inesperado|falha no sistema',
        action: RuleAction.stopAndLog,
        priority: 10,
      ),
      RuleModel(
        id: 'R007',
        name: 'Cadastro Incompleto',
        description: 'Quando faltam dados obrigatorios no cadastro',
        triggerPattern: 'campo obrigatorio|dados incompletos|preencha',
        action: RuleAction.consultAuxSystem,
        priority: 8,
      ),
      RuleModel(
        id: 'R008',
        name: 'Pop-up Desconhecido',
        description: 'Pop-up nao reconhecido - captura tela e envia para revisao',
        triggerPattern: '__UNKNOWN_POPUP__',
        action: RuleAction.takeScreenshot,
        priority: 1,
      ),
      RuleModel(
        id: 'R009',
        name: 'Regra Dourada (STOP)',
        description: 'Se nenhuma regra casar: PARAR e pedir humano',
        triggerPattern: '__NO_MATCH__',
        action: RuleAction.stopAndLog,
        priority: 0,
      ),
    ]);

    // --- 11 Regras BMG-Especificas (R010-R020) ---
    _rules.addAll([
      RuleModel(
        id: 'R010',
        name: 'Script de Atendimento',
        description: 'Dialog com script obrigatorio - clicar FECHAR',
        triggerPattern: 'script de atendimento|leia o script',
        action: RuleAction.clickFechar,
        priority: 10,
        isBmgRule: true,
      ),
      RuleModel(
        id: 'R011',
        name: 'Cliente Vulneravel',
        description: 'Alerta de cliente vulneravel/sensivel - clicar FECHAR',
        triggerPattern: 'cliente vulneravel|atencao.*sensivel|cliente.*especial',
        action: RuleAction.clickFechar,
        priority: 10,
        isBmgRule: true,
      ),
      RuleModel(
        id: 'R012',
        name: 'Finalizar Atendimento',
        description: 'Dialog "Deseja finalizar?" - clicar CONFIRMAR',
        triggerPattern: 'finalizar atendimento|deseja finalizar|encerrar atend',
        action: RuleAction.clickConfirmar,
        priority: 9,
        isBmgRule: true,
      ),
      RuleModel(
        id: 'R013',
        name: 'Oferta Disponivel',
        description: 'Simulacao retornou oferta - continuar fluxo',
        triggerPattern: 'oferta disponivel|valor aprovado|credito disponivel',
        action: RuleAction.continueFlow,
        priority: 8,
        isBmgRule: true,
      ),
      RuleModel(
        id: 'R014',
        name: 'Produto Indisponivel',
        description: 'Produto sem margem no portal BMG',
        triggerPattern: 'produto indisponivel|sem margem.*consignado|nao elegivel',
        action: RuleAction.markNoOffer,
        priority: 7,
        isBmgRule: true,
      ),
      RuleModel(
        id: 'R015',
        name: 'Validacao Biometrica',
        description: 'Tela de biometria - clicar PULAR',
        triggerPattern: 'validacao biometrica|biometria|reconhecimento facial',
        action: RuleAction.clickPular,
        priority: 10,
        isBmgRule: true,
      ),
      RuleModel(
        id: 'R016',
        name: 'Erro de Simulacao',
        description: 'Simulacao falhou - tentar novamente ou pular',
        triggerPattern: 'erro.*simulacao|falha.*simular|timeout.*simulacao',
        action: RuleAction.retry,
        priority: 8,
        isBmgRule: true,
      ),
      RuleModel(
        id: 'R017',
        name: 'Limite de Atendimento',
        description: 'Limite diario atingido no portal BMG',
        triggerPattern: 'limite.*atendimento|maximo.*diario|limite.*atingido',
        action: RuleAction.stopAndLog,
        priority: 10,
        isBmgRule: true,
      ),
      RuleModel(
        id: 'R018',
        name: 'Popup Generico FECHAR',
        description: 'Popup com botao FECHAR visivel',
        triggerPattern: 'fechar|close|ok.*entendi',
        action: RuleAction.clickFechar,
        priority: 5,
        isBmgRule: true,
      ),
      RuleModel(
        id: 'R019',
        name: 'Contrato em Andamento',
        description: 'Cliente com contrato ativo - clicar DESISTIR',
        triggerPattern: 'contrato.*andamento|operacao.*curso|ja possui',
        action: RuleAction.clickDesistir,
        priority: 8,
        isBmgRule: true,
      ),
      RuleModel(
        id: 'R020',
        name: 'IN100 / Dados Beneficio',
        description: 'Consulta IN100 ou dados de beneficio pendente',
        triggerPattern: 'in100|dados.*beneficio|consulta.*inss|aguardando.*in100',
        action: RuleAction.skipStep,
        priority: 7,
        isBmgRule: true,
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
    _addLog(LogLevel.success, 'Modulos carregados: ${moduleStatuses.length} prontos');
    _addLog(LogLevel.info, 'Regras ativas: $activeRulesCount ($genericRulesCount genericas + $bmgRulesCount BMG)');
    _setState(AgentState.idle);
    _processNextLead();
    notifyListeners();
  }

  void stopAgent() {
    _simulationTimer?.cancel();
    _mode = AgentMode.stopped;
    _setState(AgentState.stopped);
    _addLog(LogLevel.warning, 'Agente parado pelo operador');
    _addLog(LogLevel.info, 'Vision API: ${_visionStats.apiCalls} chamadas, ~\$${_visionStats.estimatedCost.toStringAsFixed(4)}');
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
      _SimStep(AgentState.loggingInMainSystem, 1500, 'Acessando portal BMG (anti-detection ativo)...'),
      _SimStep(AgentState.fillingForm, 2000, 'Navegando balde CNC Novo...'),
      _SimStep(AgentState.checkingPopup, 1000, 'Vision API: analisando screenshot...'),
    ];

    // Simular cenario aleatorio com BMG-specific behavior
    final scenario = random.nextInt(100);

    // Simular chamada Vision API
    _visionStats.apiCalls++;
    _visionStats.screenshotsAnalyzed++;
    _visionStats.totalTokens += 800 + random.nextInt(1200);
    _visionStats.estimatedCost = _visionStats.totalTokens * 0.00001;
    _visionStats.lastCallAt = DateTime.now();

    if (scenario < 12) {
      // Cenario: popup Script de Atendimento (regra R010)
      stateSequence.addAll([
        _SimStep(AgentState.interpretingScreen, 1200,
            'Vision: popup "Script de Atendimento" detectado'),
        _SimStep(AgentState.checkingPopup, 800,
            'Regra R010: clicando FECHAR (anti-detection: Bezier mouse)'),
        _SimStep(AgentState.interpretingScreen, 600,
            'Vision: popup fechado com sucesso'),
      ]);
      _visionStats.popupsDetected++;
    } else if (scenario < 20) {
      // Cenario: popup Cliente Vulneravel (regra R011)
      stateSequence.addAll([
        _SimStep(AgentState.interpretingScreen, 1200,
            'Vision: alerta "Cliente Vulneravel/Sensivel" detectado'),
        _SimStep(AgentState.checkingPopup, 800,
            'Regra R011: clicando FECHAR'),
      ]);
      _visionStats.popupsDetected++;
    } else if (scenario < 28) {
      // Cenario: biometria (regra R015)
      stateSequence.addAll([
        _SimStep(AgentState.interpretingScreen, 1200,
            'Vision: tela de "Validacao Biometrica" detectada'),
        _SimStep(AgentState.checkingPopup, 800,
            'Regra R015: clicando PULAR'),
      ]);
      _visionStats.popupsDetected++;
    } else if (scenario < 35) {
      // Cenario: popup desconhecido -> golden rule
      stateSequence.addAll([
        _SimStep(AgentState.interpretingScreen, 1200,
            'Vision: popup DESCONHECIDO detectado!'),
        _SimStep(AgentState.takingScreenshot, 800,
            'Regra R009 (Golden Rule): STOP - pedindo revisao humana'),
        _SimStep(AgentState.sendingToReview, 500,
            'Screenshot salvo, enviando para revisao humana'),
      ]);
      _visionStats.popupsDetected++;
    }

    // Fluxo de simulacao
    if (scenario >= 35 && scenario < 45) {
      // Sem oferta
      stateSequence.addAll([
        _SimStep(AgentState.runningSimulation, 2000, 'Clicando SIMULAR (botao laranja verificado via Vision)...'),
        _SimStep(AgentState.readingResult, 1000, 'Vision: "Produto Indisponivel" - sem margem'),
        _SimStep(AgentState.markingNoOffer, 500, 'Regra R014: marcando sem oferta + DESISTIR'),
        _SimStep(AgentState.finalizingLead, 500, 'Lead finalizado - sem oferta'),
      ]);
      _visionStats.apiCalls++;
    } else if (scenario >= 45) {
      // Sucesso - extrair produtos
      final value = (random.nextDouble() * 15000 + 500).roundToDouble();
      final parcelas = random.nextInt(72) + 6;
      stateSequence.addAll([
        _SimStep(AgentState.runningSimulation, 2500, 'Vision: campos preenchidos, clicando SIMULAR...'),
        _SimStep(AgentState.readingResult, 1200,
            'Vision: extraiu "CNC Superconta BMG INSS" R\$ ${value.toStringAsFixed(2)} em ${parcelas}x'),
        _SimStep(AgentState.copyingValue, 800,
            'ExcelManager: escrevendo BALDES.xlsx (Col A-K, CPF dedup)'),
        _SimStep(AgentState.registeringValue, 1000,
            'Clicando DESISTIR + confirmando dialog'),
        _SimStep(AgentState.savingLog, 500, 'Log salvo + screenshot de resultado'),
        _SimStep(AgentState.finalizingLead, 500,
            'Lead concluido! CNC: R\$ ${value.toStringAsFixed(2)} em ${parcelas}x'),
      ]);
      _visionStats.productsExtracted++;
      _visionStats.apiCalls += 2;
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

    if (scenario >= 28 && scenario < 35) {
      _currentLead!.status = LeadStatus.humanReview;
      _currentLead!.needsHumanReview = true;
      _stats.humanReviewCount++;
      _addLog(LogLevel.warning,
          'LEAD ${_currentLead!.id}: Enviado para revisao humana (popup desconhecido)');
    } else if (scenario >= 35 && scenario < 45) {
      _currentLead!.status = LeadStatus.noOffer;
      _stats.noOfferCount++;
      _addLog(LogLevel.info,
          'LEAD ${_currentLead!.id}: Sem oferta disponivel (R014)');
    } else if (scenario >= 45) {
      _currentLead!.status = LeadStatus.completed;
      _currentLead!.availableValue =
          (random.nextDouble() * 15000 + 500).roundToDouble();
      _stats.successCount++;
      _stats.totalValueFound += _currentLead!.availableValue!;
      _addLog(LogLevel.success,
          'LEAD ${_currentLead!.id}: CNC R\$ ${_currentLead!.availableValue!.toStringAsFixed(2)} -> BALDES.xlsx');
    } else {
      _currentLead!.status = LeadStatus.error;
      _currentLead!.errorMessage = 'Popup desconhecido - Golden Rule ativada';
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
