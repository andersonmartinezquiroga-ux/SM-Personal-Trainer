"""Frozen, original synthetic corpus, no personal data or feedback capture."""
import json
import os
from pathlib import Path
from supervised_local import AdvisoryRouter,train,predict,digest,tokens

DATASET={
 "train":[
 ["calcular suma de cantidades","calculator"],["calcular promedio de numeros","calculator"],["resolver calculo de porcentajes","calculator"],["operacion matematica de division","calculator"],["calcular total de valores","calculator"],
 ["investigar fuentes de un tema","research"],["buscar referencias de investigacion","research"],["revisar fuentes documentales","research"],["investigar antecedentes de un informe","research"],["consultar evidencia y referencias","research"],
 ["crear pagina web estatica","static_page"],["disenar sitio web html","static_page"],["crear plantilla de pagina html","static_page"],["construir sitio web sencillo","static_page"],["disenar pagina de presentacion","static_page"]],
 "validation":[
 ["calcular division y promedio","calculator"],["resolver operacion de suma","calculator"],["investigar evidencia documental","research"],["buscar fuentes y antecedentes","research"],["crear sitio html sencillo","static_page"],["disenar plantilla web estatica","static_page"]],
 "test":[
 ["necesito calcular porcentajes de valores","calculator"],["resolver suma de cantidades","calculator"],["obtener promedio con operacion matematica","calculator"],
 ["consultar fuentes para investigacion","research"],["revisar antecedentes y referencias","research"],["buscar evidencia documental de un tema","research"],
 ["construir pagina estatica html","static_page"],["crear sitio de presentacion web","static_page"],["disenar plantilla html sencilla","static_page"]]
}

def accuracy(model,rows):
    return sum(predict(model,t)["label"]==y for t,y in rows)/len(rows)

def main():
    assert __debug__
    sets=[{tuple(tokens(t)) for t,y in DATASET[k]} for k in ("train","validation","test")]
    assert all(len(sets[i])==len(DATASET[k]) for i,k in enumerate(("train","validation","test")))
    assert not (sets[0]&sets[1] or sets[0]&sets[2] or sets[1]&sets[2])
    model=train(DATASET["train"])
    assert model==train(DATASET["train"])
    val=accuracy(model,DATASET["validation"])
    test=accuracy(model,DATASET["test"])
    baseline=sum(y=="calculator" for t,y in DATASET["test"])/len(DATASET["test"])
    assert val>=0.66 and test>=0.66 and test>baseline
    router=AdvisoryRouter()
    query=DATASET["test"][0][0]
    assert router.suggest(query)["label"] is None
    for approved,hash_value in [(False,digest(model)),(True,"bad")]:
        try: router.activate(model,hash_value,approved=approved)
        except PermissionError: pass
        else: raise AssertionError("unauthorized activation")
    router.activate(model,digest(model),approved=True)
    assert router.suggest(query)["advisory_only"] is True
    assert router.suggest("xyzzy quux zzzz")["label"] is None
    router.rollback()
    assert router.suggest(query)["reason"]=="disabled"
    out=Path(os.environ["SC360_LEARNING_OUTPUT"])
    out.mkdir(mode=0o700,exist_ok=False)
    for name,value in [("dataset",DATASET),("model",model),("metrics",{"validation_accuracy":val,"test_accuracy":test,"majority_baseline":baseline,"dataset_sha256":digest(DATASET),"model_sha256":digest(model)})]:
        (out/(name+".json")).write_text(json.dumps(value,ensure_ascii=False,sort_keys=True,indent=2))
    print(f"LEARNING067_RESULT train=15 validation=6 test=9 baseline={baseline:.4f} validation_accuracy={val:.4f} test_accuracy={test:.4f} dataset_sha256={digest(DATASET)} model_sha256={digest(model)} exact_duplicate_leakage=0 rollback=1 approval_denied=2 unknown_abstention=1 advisory_only=1")
if __name__=="__main__": main()
