/// Todos os estados possives da maquina de estados do agente
enum AgentState {
  idle,
  readingLead,
  loggingInMainSystem,
  fillingForm,
  checkingPopup,
  interpretingScreen,
  consultingAuxSystem,
  fetchingClientData,
  returningToMain,
  runningSimulation,
  readingResult,
  copyingValue,
  registeringValue,
  savingLog,
  takingScreenshot,
  markingNoOffer,
  sendingToReview,
  handlingError,
  finalizingLead,
  paused,
  stopped,
}

extension AgentStateX on AgentState {
  String get label => switch (this) {
    AgentState.idle => 'Ocioso',
    AgentState.readingLead => 'Lendo Lead',
    AgentState.loggingInMainSystem => 'Login Sistema Principal',
    AgentState.fillingForm => 'Preenchendo Cadastro',
    AgentState.checkingPopup => 'Verificando Pop-up',
    AgentState.interpretingScreen => 'Interpretando Tela',
    AgentState.consultingAuxSystem => 'Consultando Sistema Auxiliar',
    AgentState.fetchingClientData => 'Buscando Dados do Cliente',
    AgentState.returningToMain => 'Voltando ao Sistema Principal',
    AgentState.runningSimulation => 'Executando Simulacao',
    AgentState.readingResult => 'Lendo Resultado',
    AgentState.copyingValue => 'Copiando Valor',
    AgentState.registeringValue => 'Registrando no Sistema',
    AgentState.savingLog => 'Salvando Log',
    AgentState.takingScreenshot => 'Capturando Tela',
    AgentState.markingNoOffer => 'Marcando Sem Oferta',
    AgentState.sendingToReview => 'Enviando para Revisao',
    AgentState.handlingError => 'Tratando Erro',
    AgentState.finalizingLead => 'Finalizando Lead',
    AgentState.paused => 'Pausado',
    AgentState.stopped => 'Parado',
  };

  int get order => switch (this) {
    AgentState.idle => 0,
    AgentState.readingLead => 1,
    AgentState.loggingInMainSystem => 2,
    AgentState.fillingForm => 3,
    AgentState.checkingPopup => 4,
    AgentState.interpretingScreen => 5,
    AgentState.consultingAuxSystem => 6,
    AgentState.fetchingClientData => 7,
    AgentState.returningToMain => 8,
    AgentState.runningSimulation => 9,
    AgentState.readingResult => 10,
    AgentState.copyingValue => 11,
    AgentState.registeringValue => 12,
    AgentState.savingLog => 13,
    AgentState.takingScreenshot => 13,
    AgentState.markingNoOffer => 12,
    AgentState.sendingToReview => 12,
    AgentState.handlingError => 14,
    AgentState.finalizingLead => 15,
    AgentState.paused => -1,
    AgentState.stopped => -2,
  };

  bool get isTerminal => switch (this) {
    AgentState.finalizingLead ||
    AgentState.markingNoOffer ||
    AgentState.sendingToReview ||
    AgentState.handlingError => true,
    _ => false,
  };
}

/// Fluxo principal simplificado para visualizacao
List<AgentState> get mainFlowStates => [
  AgentState.readingLead,
  AgentState.loggingInMainSystem,
  AgentState.fillingForm,
  AgentState.checkingPopup,
  AgentState.runningSimulation,
  AgentState.readingResult,
  AgentState.copyingValue,
  AgentState.registeringValue,
  AgentState.finalizingLead,
];
