import 'dart:async';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';
import 'package:alerta_ciudadana/services/workflow_client.dart';
import 'package:alerta_ciudadana/ui/ai_simulation_panel.dart';
import 'package:alerta_ciudadana/ui/operator_ai_simulation_layer.dart';

Map<String, dynamic> item(String id, {String stage = 'Recibida'}) => {
  'id': id,
  'stage': stage,
  'cameraId': 'phone-sim-1',
  'latitude': -8.11,
  'longitude': -79.02,
  'confidence': .65,
  'modelVersion': 'pilot',
  'events': [],
};

Widget harness(
  AiSimulationRequest request, {
  bool enabled = true,
  bool active = true,
  void Function(Set<Marker>)? onMarkers,
}) => MaterialApp(
  home: MediaQuery(
    data: const MediaQueryData(disableAnimations: true),
    child: Scaffold(
      body: OperatorAiSimulationLayer(
        enabled: enabled,
        active: active,
        request: request,
        builder: (markers) {
          onMarkers?.call(markers);
          return Text('Mapa: ${markers.length}');
        },
      ),
    ),
  ),
);

void main() {
  const channel = MethodChannel('trujillo360/proximity');
  final signals = <bool>[];
  setUp(() {
    signals.clear();
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(channel, (call) async {
          if (call.method == 'sosIncomingAlarm') {
            signals.add((call.arguments as Map)['enabled'] as bool);
          }
          return null;
        });
  });
  tearDown(
    () => TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(channel, null),
  );

  testWidgets('Caso creado aparece en mapa, suena y permite silenciar', (
    tester,
  ) async {
    Set<Marker> markers = {};
    Future<dynamic> request(
      String method,
      String path, {
      Map<String, dynamic>? body,
      Map<String, String>? query,
    }) async => [item('case-1')];
    await tester.pumpWidget(
      harness(request, onMarkers: (value) => markers = value),
    );
    await tester.pump();
    expect(find.text('Alerta de cámara IA · Simulación'), findsOneWidget);
    expect(markers.single.position, const LatLng(-8.11, -79.02));
    expect(markers.single.markerId.value, 'simulation-case-1');
    expect(signals.last, true);
    await tester.tap(find.byTooltip('Silenciar cámara IA'));
    await tester.pump();
    expect(signals.last, false);
    await tester.pumpWidget(const SizedBox());
    await tester.pump();
  });

  testWidgets('Aviso abre el mismo flujo de atención de simulación', (
    tester,
  ) async {
    Future<dynamic> request(
      String method,
      String path, {
      Map<String, dynamic>? body,
      Map<String, String>? query,
    }) async => [item('case-1')];
    await tester.pumpWidget(harness(request));
    await tester.pump();
    await tester.tap(find.text('Atender cámara IA'));
    await tester.pumpAndSettle();
    expect(find.text('Atender simulación IA'), findsOneWidget);
    expect(find.text('Estado: Recibida'), findsOneWidget);
    expect(find.text('En revisión'), findsOneWidget);
    expect(find.text('Historial de atención'), findsOneWidget);
    expect(signals.last, false);
    await tester.pumpWidget(const SizedBox());
    await tester.pump();
  });

  testWidgets('Recarga periódica agrega y retira alerta al atender', (
    tester,
  ) async {
    var rows = <Map<String, dynamic>>[];
    Future<dynamic> request(
      String method,
      String path, {
      Map<String, dynamic>? body,
      Map<String, String>? query,
    }) async => rows;
    await tester.pumpWidget(harness(request));
    await tester.pump();
    expect(find.text('Atender cámara IA'), findsNothing);
    rows = [item('case-1')];
    await tester.pump(const Duration(seconds: 6));
    await tester.pump();
    expect(find.text('Atender cámara IA'), findsOneWidget);
    rows = [
      item('case-1', stage: 'En revisión'),
      item('closed', stage: 'Cerrada'),
    ];
    await tester.pump(const Duration(seconds: 6));
    await tester.pump();
    expect(find.text('Atender cámara IA'), findsNothing);
    expect(find.text('Mapa: 1'), findsOneWidget);
    expect(signals.last, false);
    await tester.pumpWidget(const SizedBox());
    await tester.pump();
  });

  testWidgets('Sin rol operador y con mapa inactivo no consulta casos', (
    tester,
  ) async {
    var calls = 0;
    Future<dynamic> request(
      String method,
      String path, {
      Map<String, dynamic>? body,
      Map<String, String>? query,
    }) async {
      calls++;
      return [item('case-1')];
    }

    await tester.pumpWidget(harness(request, enabled: false));
    await tester.pump(const Duration(seconds: 7));
    expect(calls, 0);
    expect(find.text('Mapa: 0'), findsOneWidget);
    await tester.pumpWidget(harness(request, active: false));
    await tester.pump(const Duration(seconds: 7));
    expect(calls, 0);
    await tester.pumpWidget(const SizedBox());
  });

  testWidgets(
    'Una respuesta anterior no revela casos después de perder el rol',
    (tester) async {
      final response = Completer<dynamic>();
      Future<dynamic> request(
        String method,
        String path, {
        Map<String, dynamic>? body,
        Map<String, String>? query,
      }) => response.future;
      await tester.pumpWidget(harness(request));
      await tester.pump();
      await tester.pumpWidget(harness(request, enabled: false));
      response.complete([item('case-1')]);
      await tester.pump();
      expect(find.text('Mapa: 0'), findsOneWidget);
      expect(find.text('Atender cámara IA'), findsNothing);
      await tester.pumpWidget(const SizedBox());
    },
  );

  testWidgets(
    'Otra detección vuelve a avisar después de silenciar la anterior',
    (tester) async {
      var rows = [item('case-1')];
      Future<dynamic> request(
        String method,
        String path, {
        Map<String, dynamic>? body,
        Map<String, String>? query,
      }) async => rows;
      await tester.pumpWidget(harness(request));
      await tester.pump();
      await tester.tap(find.byTooltip('Silenciar cámara IA'));
      await tester.pump();
      expect(signals.last, false);
      rows = [item('case-2'), item('case-1')];
      await tester.pump(const Duration(seconds: 6));
      await tester.pump();
      expect(
        find.text('2 posible(s) forcejeo(s) pendiente(s) de revisión.'),
        findsOneWidget,
      );
      expect(signals.last, true);
      await tester.pumpWidget(const SizedBox());
      await tester.pump();
    },
  );

  testWidgets(
    'En segundo plano detiene sonido y consultas, al volver actualiza',
    (tester) async {
      var calls = 0;
      Future<dynamic> request(
        String method,
        String path, {
        Map<String, dynamic>? body,
        Map<String, String>? query,
      }) async {
        calls++;
        return [item('case-1')];
      }

      await tester.pumpWidget(harness(request));
      await tester.pump();
      expect(signals.last, true);
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.paused);
      await tester.pump();
      expect(signals.last, false);
      final before = calls;
      await tester.pump(const Duration(seconds: 12));
      expect(calls, before);
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
      await tester.pump();
      expect(calls, greaterThan(before));
      expect(signals.last, true);
      await tester.pumpWidget(const SizedBox());
      await tester.pump();
    },
  );

  testWidgets(
    'Permiso revocado retira datos y muestra error sin falsa alarma',
    (tester) async {
      var denied = false;
      Future<dynamic> request(
        String method,
        String path, {
        Map<String, dynamic>? body,
        Map<String, String>? query,
      }) async {
        if (denied) throw WorkflowFailure('Sin acceso', status: 403);
        return [item('case-1')];
      }

      await tester.pumpWidget(harness(request));
      await tester.pump();
      denied = true;
      await tester.pump(const Duration(seconds: 6));
      await tester.pump();
      expect(find.text('Mapa: 0'), findsOneWidget);
      expect(find.text('Atender cámara IA'), findsNothing);
      expect(
        find.textContaining('No se pudo actualizar la cámara IA'),
        findsOneWidget,
      );
      expect(signals.last, false);
      await tester.pumpWidget(const SizedBox());
      await tester.pump();
    },
  );
}
