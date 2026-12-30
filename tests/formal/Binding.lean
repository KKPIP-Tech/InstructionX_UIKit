/- 命令快捷键。用键值表示 Qt 解析后的同一组合，用文本值表示大小写折叠后的拼写。
   只覆盖单个组合，冲突判断与按键的系统投递分开验证。 -/
namespace IXBinding

structure Key where
  spelling : Nat
  chord : Nat

structure Result where
  a : Bool
  b : Bool
  conflict : Bool
  deriving DecidableEq

def bind (matchKey : Key → Nat) (a b : Key) (present enabled : Bool) : Result :=
  if present && matchKey a == matchKey b then ⟨false,false,true⟩
  else ⟨enabled,present,false⟩

theorem semantic_conflict (a b : Key) (enabled : Bool) (h : a.chord = b.chord) :
    bind Key.chord a b true enabled = ⟨false,false,true⟩ := by simp [bind,h]

theorem independent (a b : Key) (enabled : Bool) (h : a.chord ≠ b.chord) :
    bind Key.chord a b true enabled = ⟨enabled,true,false⟩ := by simp [bind,h]

theorem recover (a b : Key) (enabled : Bool) (key : Key → Nat) :
    bind key a b false enabled = ⟨enabled,false,false⟩ := by simp [bind]

theorem disabled (a b : Key) (present : Bool) (key : Key → Nat) :
    (bind key a b present false).a = false := by unfold bind; split <;> rfl

theorem safe (a b : Key) (p e : Bool)
    (ha : (bind Key.chord a b p e).a = true)
    (hb : (bind Key.chord a b p e).b = true) :
    a.chord ≠ b.chord := by
  intro same
  cases p
  · simp [recover] at hb
  · simp [semantic_conflict _ _ _ same] at ha

theorem divergence (a b : Key) (enabled : Bool)
    (same : a.chord = b.chord) (different : a.spelling ≠ b.spelling) :
    bind Key.spelling a b true enabled ≠ bind Key.chord a b true enabled := by
  rw [semantic_conflict _ _ _ same]
  simp [bind,different]

-- 0、1、4 大小写不同。2 改变修饰键顺序，3 改变修饰键本身。
def parse : Nat → Option Key
  | 0 | 1 | 4 => some ⟨0,0⟩
  | 2 => some ⟨1,0⟩
  | 3 => some ⟨2,1⟩
  | _ => none

def out (a b : Key) (present enabled : Bool) : List Nat :=
  let r := bind Key.chord a b present enabled
  [r.a.toNat,r.b.toNat,r.conflict.toNat,
   (present && a.chord == b.chord).toNat,enabled.toNat]

def walk (a b : Key) (p e : Bool) : List (List Nat) → Option (List (List Nat))
  | [] => some [out a b p e]
  | row :: rows => do
    let (np,ne) ← match row with
      | [1] => if p then none else some (true,e)
      | [2] => some (false,e)
      | [3,0] => some (p,false)
      | [3,1] => some (p,true)
      | [4] => some (p,e)
      | _ => none
    return out a b p e :: (← walk a b np ne rows)

def replay : List (List Nat) → Option (List (List Nat))
  | [i,j] :: rows => do walk (← parse i) (← parse j) false true rows
  | _ => none

def cases : List (List (List Nat)) :=
  [0,1,2,3,4].flatMap fun a =>
    [0,1,2,3,4].map fun b => [[a,b],[3,0],[1],[3,1],[4],[2],[2],[1]]

#print axioms semantic_conflict
#print axioms independent
#print axioms recover
#print axioms disabled
#print axioms safe
#print axioms divergence

end IXBinding
