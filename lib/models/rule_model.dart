enum RuleAction {
  continueFlow,
  dismiss,
  retry,
  consultAuxSystem,
  markNoOffer,
  sendToReview,
  stopAndLog,
  takeScreenshot,
  skipStep,
}

extension RuleActionX on RuleAction {
  String get label => switch (this) {
    RuleAction.continueFlow => 'Continuar Fluxo',
    RuleAction.dismiss => 'Fechar/Dispensar',
    RuleAction.retry => 'Tentar Novamente',
    RuleAction.consultAuxSystem => 'Consultar Sistema Auxiliar',
    RuleAction.markNoOffer => 'Marcar Sem Oferta',
    RuleAction.sendToReview => 'Enviar para Revisao',
    RuleAction.stopAndLog => 'Parar e Registrar',
    RuleAction.takeScreenshot => 'Capturar Tela',
    RuleAction.skipStep => 'Pular Etapa',
  };
}

class RuleModel {
  final String id;
  final String name;
  final String description;
  final String triggerPattern;
  final RuleAction action;
  final int priority;
  bool isActive;
  int timesTriggered;

  RuleModel({
    required this.id,
    required this.name,
    required this.description,
    required this.triggerPattern,
    required this.action,
    this.priority = 0,
    this.isActive = true,
    this.timesTriggered = 0,
  });
}
