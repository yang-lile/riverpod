import 'dart:math';

import 'package:riverpod/riverpod.dart';

/* SNIPPET START */

final diceRollProvider = Provider.autoDispose((ref) {
  // {@template dice}
  // 这个提供者程序是 `.autoDispose` 的，取消监听后
  // 会释放它当前暴露的状态。
  // 之后每当再次监听这个提供者程序时，
  // 都会重新掷一次骰子并暴露新的结果。
  // {@endtemplate}
  final dice = Random().nextInt(10);
  return dice.isEven;
});

final cachedDiceRollProvider = Provider.autoDispose((ref) {
  final coin = Random().nextInt(10);
  if (coin > 5) throw Exception('Way too large.');
  // {@template keepAlive}
  // 上面的条件可能会失败；
  // 如果没有失败，下面这条指令会让提供者程序保留
  // 已缓存的状态，即使已经没有任何监听者。
  // {@endtemplate}
  ref.keepAlive();
  return coin.isEven;
});
