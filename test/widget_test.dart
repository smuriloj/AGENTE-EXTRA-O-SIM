import 'package:flutter_test/flutter_test.dart';
import 'package:lead_activator/main.dart';

void main() {
  testWidgets('App loads correctly', (WidgetTester tester) async {
    await tester.pumpWidget(const LeadActivatorApp());
    expect(find.text('Lead Activator'), findsOneWidget);
  });
}
