import 'dart:async';
import 'package:firebase_auth/firebase_auth.dart';
import 'package:firebase_core/firebase_core.dart';
import 'package:flutter/material.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';
import '../services/active_call.dart';
import '../services/operator_duty.dart';
import '../services/workflow_client.dart';
import 'ai_simulation_panel.dart';
import 'sos_incoming_attention.dart';

/// Operator map alerts for private camera cases. Never creates citizen SOSs.
class OperatorAiSimulationLayer extends StatefulWidget {
  const OperatorAiSimulationLayer({
    super.key,
    required this.enabled,
    required this.active,
    required this.builder,
    this.request,
  });
  final bool enabled, active;
  final Widget Function(Set<Marker>) builder;
  final AiSimulationRequest? request;

  @override
  State<OperatorAiSimulationLayer> createState() =>
      _OperatorAiSimulationLayerState();
}

class _OperatorAiSimulationLayerState extends State<OperatorAiSimulationLayer>
    with WidgetsBindingObserver {
  List<Map<String, dynamic>> cases = [];
  Timer? timer;
  StreamSubscription<User?>? auth;
  bool busy = false, foreground = true, opening = false;
  int generation = 0;
  String? error;
  final soundAllowed = ValueNotifier(true);

  String? get account => widget.request != null
      ? 'test'
      : Firebase.apps.isEmpty
      ? null
      : FirebaseAuth.instance.currentUser?.uid;

  bool get visible =>
      mounted &&
      widget.enabled &&
      widget.active &&
      foreground &&
      (ModalRoute.of(context)?.isCurrent ?? true) &&
      TickerMode.valuesOf(context).enabled;

  Future<dynamic> request(
    String method,
    String path, {
    Map<String, dynamic>? body,
    Map<String, String>? query,
  }) => (widget.request ?? WorkflowClient.request)(
    method,
    path,
    body: body,
    query: query,
  );

  void clear() {
    generation++;
    busy = false;
    cases = [];
    error = null;
  }

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    if (Firebase.apps.isNotEmpty && widget.request == null) {
      auth = FirebaseAuth.instance.authStateChanges().listen((_) {
        if (!mounted) return;
        setState(clear);
        unawaited(refresh());
      });
    }
    timer = Timer.periodic(const Duration(seconds: 6), (_) => refresh());
    WidgetsBinding.instance.addPostFrameCallback((_) => refresh());
  }

  @override
  void didUpdateWidget(covariant OperatorAiSimulationLayer oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (!widget.enabled) clear();
    if ((!oldWidget.active && widget.active) ||
        (!oldWidget.enabled && widget.enabled)) {
      WidgetsBinding.instance.addPostFrameCallback((_) => refresh());
    }
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (!mounted) return;
    soundAllowed.value = state == AppLifecycleState.resumed;
    setState(() => foreground = state == AppLifecycleState.resumed);
    if (foreground) unawaited(refresh());
  }

  Future<void> refresh() async {
    if (!visible || busy || account == null) return;
    final uid = account, ticket = ++generation;
    busy = true;
    try {
      final result = await request('GET', '/operator/ai/simulation/cases');
      final next = (result as List)
          .map((x) => Map<String, dynamic>.from(x as Map))
          .where(
            (x) => [
              'Recibida',
              'En revisión',
              'Acción registrada',
            ].contains(x['stage']),
          )
          .toList();
      if (mounted && ticket == generation && uid == account && widget.enabled) {
        setState(() {
          cases = next;
          error = null;
        });
      }
    } catch (e) {
      if (mounted && ticket == generation && uid == account && widget.enabled) {
        setState(() {
          if (e is WorkflowFailure && [401, 403].contains(e.status)) cases = [];
          error = 'No se pudo actualizar la cámara IA. Toca para reintentar.';
        });
      }
    } finally {
      if (ticket == generation) busy = false;
    }
  }

  Future<void> openCase(Map<String, dynamic> item) async {
    if (!widget.enabled || opening) return;
    setState(() => opening = true);
    await Navigator.of(context).push<void>(
      MaterialPageRoute(
        builder: (_) => SimulationCasePage(item: item, request: request),
      ),
    );
    if (!mounted) return;
    setState(() => opening = false);
    await refresh();
  }

  Set<Marker> get markers => {
    if (widget.enabled)
      for (final item in cases)
        Marker(
          markerId: MarkerId('simulation-${item['id']}'),
          position: LatLng(
            (item['latitude'] as num).toDouble(),
            (item['longitude'] as num).toDouble(),
          ),
          icon: BitmapDescriptor.defaultMarkerWithHue(
            BitmapDescriptor.hueViolet,
          ),
          zIndexInt: 3,
          infoWindow: InfoWindow(
            title: 'Simulación IA · Posible forcejeo',
            snippet: '${item['stage']}',
          ),
          onTap: () => openCase(item),
        ),
  };

  @override
  void dispose() {
    generation++;
    timer?.cancel();
    auth?.cancel();
    WidgetsBinding.instance.removeObserver(this);
    soundAllowed.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final pending = cases.where((x) => x['stage'] == 'Recibida').toList();
    return AnimatedBuilder(
      animation: Listenable.merge([ActiveCall.session, OperatorDuty.cases]),
      builder: (context, _) => SosIncomingAttention(
        key: ValueKey(pending.map((x) => x['id']).join(',')),
        active: visible && !opening && pending.isNotEmpty,
        soundAllowed: soundAllowed,
        enableSound: ActiveCall.session.value == null && !OperatorDuty.engaged,
        builder: (muted, toggleMute) => Stack(
          fit: StackFit.expand,
          children: [
            widget.builder(markers),
            if (widget.enabled && (pending.isNotEmpty || error != null))
              Positioned(
                left: 8,
                right: 80,
                bottom: 104,
                child: Material(
                  elevation: 5,
                  color: const Color(0xffffeeee),
                  borderRadius: BorderRadius.circular(14),
                  child: Padding(
                    padding: const EdgeInsets.all(12),
                    child: Column(
                      mainAxisSize: MainAxisSize.min,
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        if (pending.isNotEmpty) ...[
                          const Text(
                            'Alerta de cámara IA · Simulación',
                            style: TextStyle(fontWeight: FontWeight.bold),
                          ),
                          Text(
                            '${pending.length} posible(s) forcejeo(s) pendiente(s) de revisión.',
                          ),
                          Wrap(
                            spacing: 8,
                            children: [
                              FilledButton.icon(
                                onPressed: opening
                                    ? null
                                    : () => openCase(pending.first),
                                icon: const Icon(Icons.videocam_outlined),
                                label: const Text('Atender cámara IA'),
                              ),
                              IconButton(
                                tooltip: muted
                                    ? 'Activar sonido de cámara IA'
                                    : 'Silenciar cámara IA',
                                onPressed: toggleMute,
                                icon: Icon(
                                  muted ? Icons.volume_off : Icons.volume_up,
                                ),
                              ),
                            ],
                          ),
                        ],
                        if (error != null)
                          TextButton(onPressed: refresh, child: Text(error!)),
                      ],
                    ),
                  ),
                ),
              ),
          ],
        ),
      ),
    );
  }
}
