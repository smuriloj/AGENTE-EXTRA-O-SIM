enum LeadStatus {
  queued,
  processing,
  waitingData,
  simulating,
  completed,
  error,
  humanReview,
  noOffer,
}

extension LeadStatusX on LeadStatus {
  String get label => switch (this) {
    LeadStatus.queued => 'Na Fila',
    LeadStatus.processing => 'Processando',
    LeadStatus.waitingData => 'Buscando Dados',
    LeadStatus.simulating => 'Simulando',
    LeadStatus.completed => 'Concluido',
    LeadStatus.error => 'Erro',
    LeadStatus.humanReview => 'Revisao Humana',
    LeadStatus.noOffer => 'Sem Oferta',
  };

  String get icon => switch (this) {
    LeadStatus.queued => 'hourglass_empty',
    LeadStatus.processing => 'sync',
    LeadStatus.waitingData => 'search',
    LeadStatus.simulating => 'calculate',
    LeadStatus.completed => 'check_circle',
    LeadStatus.error => 'error',
    LeadStatus.humanReview => 'person_search',
    LeadStatus.noOffer => 'money_off',
  };
}

class LeadModel {
  final String id;
  final String name;
  final String cpf;
  final String phone;
  final String? email;
  LeadStatus status;
  String currentState;
  double? availableValue;
  String? errorMessage;
  String? screenshotPath;
  final DateTime createdAt;
  DateTime updatedAt;
  List<LogEntry> logs;
  int retryCount;
  bool needsHumanReview;

  LeadModel({
    required this.id,
    required this.name,
    required this.cpf,
    this.phone = '',
    this.email,
    this.status = LeadStatus.queued,
    this.currentState = 'idle',
    this.availableValue,
    this.errorMessage,
    this.screenshotPath,
    DateTime? createdAt,
    DateTime? updatedAt,
    List<LogEntry>? logs,
    this.retryCount = 0,
    this.needsHumanReview = false,
  })  : createdAt = createdAt ?? DateTime.now(),
        updatedAt = updatedAt ?? DateTime.now(),
        logs = logs ?? [];

  Map<String, dynamic> toJson() => {
    'id': id,
    'name': name,
    'cpf': cpf,
    'phone': phone,
    'email': email,
    'status': status.name,
    'currentState': currentState,
    'availableValue': availableValue,
    'errorMessage': errorMessage,
    'screenshotPath': screenshotPath,
    'createdAt': createdAt.toIso8601String(),
    'updatedAt': updatedAt.toIso8601String(),
    'retryCount': retryCount,
    'needsHumanReview': needsHumanReview,
  };

  factory LeadModel.fromJson(Map<String, dynamic> json) => LeadModel(
    id: json['id'] as String,
    name: json['name'] as String,
    cpf: json['cpf'] as String,
    phone: json['phone'] as String? ?? '',
    email: json['email'] as String?,
    status: LeadStatus.values.firstWhere(
      (e) => e.name == json['status'],
      orElse: () => LeadStatus.queued,
    ),
    currentState: json['currentState'] as String? ?? 'idle',
    availableValue: (json['availableValue'] as num?)?.toDouble(),
    errorMessage: json['errorMessage'] as String?,
    screenshotPath: json['screenshotPath'] as String?,
    retryCount: json['retryCount'] as int? ?? 0,
    needsHumanReview: json['needsHumanReview'] as bool? ?? false,
  );
}

class LogEntry {
  final DateTime timestamp;
  final LogLevel level;
  final String message;
  final String? state;
  final String? screenshotUrl;

  LogEntry({
    DateTime? timestamp,
    required this.level,
    required this.message,
    this.state,
    this.screenshotUrl,
  }) : timestamp = timestamp ?? DateTime.now();

  Map<String, dynamic> toJson() => {
    'timestamp': timestamp.toIso8601String(),
    'level': level.name,
    'message': message,
    'state': state,
    'screenshotUrl': screenshotUrl,
  };
}

enum LogLevel { info, success, warning, error, debug }
