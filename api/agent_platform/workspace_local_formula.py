"""Bounded, non-executing local spreadsheet formula compiler and calculation oracle.

The grammar intentionally excludes external workbooks, dynamic/named references,
macros, arbitrary functions, arrays/spills and approximate lookups. Excel retains
the original formula strings; calculated values are evidence, not cached OOXML.
"""
from __future__ import annotations

import math
import re
import statistics
from fnmatch import fnmatchcase
from decimal import Decimal, ROUND_HALF_UP, ROUND_UP, ROUND_DOWN, localcontext
from dataclasses import dataclass

from openpyxl.formula import Tokenizer
from openpyxl.utils.cell import coordinate_to_tuple

_CELL=re.compile(r"\$?([A-Za-z]{1,2})\$?([1-9][0-9]{0,2})\Z")
MAX_FORMULAS_PER_SHEET=1000
MAX_FORMULAS_PER_WORKBOOK=3000
MAX_DEPENDENCIES=300_000
MAX_OPERATIONS=600_000
# (minimum, maximum) argument counts, checked even in unevaluated branches.
FUNCTIONS={
    **{name:(1,32) for name in ("SUM","AVERAGE","MIN","MAX","COUNT","COUNTA","PRODUCT","SUMSQ","SUMPRODUCT","MEDIAN","STDEV.S","STDEV.P","VAR.S","VAR.P","AND","OR","CONCAT","CONCATENATE")},
    **{name:(1,1) for name in ("ABS","INT","SQRT","NOT","LEN","TRIM","LOWER","UPPER","ISNUMBER","ISTEXT","ISBLANK","COUNTBLANK")},
    **{name:(2,2) for name in ("ROUND","ROUNDUP","ROUNDDOWN","MOD","POWER","IFERROR","IFNA","COUNTIF","EXACT","CEILING","FLOOR")},
    "IF":(2,3),"SUMIF":(2,3),"AVERAGEIF":(2,3),"COUNTIFS":(2,16),"SUMIFS":(3,17),"AVERAGEIFS":(3,17),
    "LEFT":(1,2),"RIGHT":(1,2),"MID":(3,3),"INDEX":(2,3),"MATCH":(3,3),
    "VLOOKUP":(4,4),"HLOOKUP":(4,4),"XLOOKUP":(3,4),
    "PMT":(3,5),"PV":(3,5),"FV":(3,5),"NPV":(2,32),
}
PRECEDENCE={"=":10,"<>":10,"<":10,"<=":10,">":10,">=":10,"&":20,"+":30,"-":30,"*":40,"/":40,"^":50}


class UnsupportedFormula(ValueError):
    """Outside the independently verified evaluator semantics."""


class CalculationError(ValueError):
    def __init__(self,code="VALUE"):
        self.code=code
        super().__init__("Formula calculation failed")


def coordinate(address):
    if not isinstance(address,str) or not _CELL.fullmatch(address):
        raise ValueError("Invalid local spreadsheet reference")
    row,col=coordinate_to_tuple(address.replace("$","").upper())
    if row>500 or col>40:raise ValueError("Formula outside spreadsheet bounds")
    return row,col


@dataclass(frozen=True)
class Reference:
    sheet:str
    top:int
    left:int
    bottom:int
    right:int

    def keys(self):
        return ((self.sheet,r,c) for r in range(self.top,self.bottom+1) for c in range(self.left,self.right+1))

    @property
    def size(self):
        return (self.bottom-self.top+1)*(self.right-self.left+1)


@dataclass
class RefValue:
    rows:list

    def flat(self):
        return [v for row in self.rows for v in row]


def reference(value,sheet,names):
    if "!" in value:
        raw,value=value.rsplit("!",1)
        if raw.startswith("'") and raw.endswith("'"):
            raw=raw[1:-1].replace("''","'")
        if any(c in raw for c in "[]:\\/|") or raw.casefold() not in names:
            raise ValueError("External or unknown spreadsheet reference")
        sheet=names[raw.casefold()]
    if "!" in value or any(ch in value for ch in "[]|"):
        raise ValueError("External or unknown spreadsheet reference")
    parts=value.split(":")
    if len(parts)>2:raise ValueError("Invalid local spreadsheet reference")
    top,left=coordinate(parts[0])
    bottom,right=coordinate(parts[-1])
    if bottom<top or right<left:raise ValueError("Invalid SUM range")
    return Reference(sheet,top,left,bottom,right)


class Parser:
    def __init__(self,formula,sheet,names):
        if not isinstance(formula,str) or not formula.startswith("=") or not 2<=len(formula)<=500 or any(ord(ch)<32 for ch in formula):
            raise ValueError("Invalid formula")
        try:tokens=Tokenizer(formula).items
        except Exception:raise ValueError("Invalid formula") from None
        self.tokens=[t for t in tokens if t.type!="WHITE-SPACE"]
        if not self.tokens or len(self.tokens)>200:raise ValueError("Formula token bound")
        self.i=0
        self.sheet,self.names=sheet,names
        self.refs=[]

    def peek(self):
        return self.tokens[self.i] if self.i<len(self.tokens) else None

    def pop(self):
        token=self.peek()
        if token is None:raise ValueError("Invalid arithmetic formula")
        self.i+=1
        return token

    def closing(self,kind):
        token=self.pop()
        if token.type!=kind or token.subtype!="CLOSE":
            raise ValueError("Invalid arithmetic formula")

    def expression(self,minimum=0,depth=0):
        if depth>32:raise ValueError("Formula nesting exceeds bound")
        token=self.pop()
        if token.type=="OPERATOR-PREFIX" and token.value in ("+","-"):
            node=("unary",token.value,self.expression(70,depth+1))
        elif token.type=="PAREN" and token.subtype=="OPEN":
            node=self.expression(0,depth+1)
            self.closing("PAREN")
        elif token.type=="FUNC" and token.subtype=="OPEN":
            name=token.value[:-1].upper().removeprefix("_XLFN.")
            if name not in FUNCTIONS:raise ValueError("Unsupported spreadsheet function")
            args=[]
            if not (self.peek() and self.peek().type=="FUNC" and self.peek().subtype=="CLOSE"):
                while True:
                    args.append(self.expression(0,depth+1))
                    if not (self.peek() and self.peek().type=="SEP" and self.peek().subtype=="ARG"):break
                    self.pop()
            self.closing("FUNC")
            lo,hi=FUNCTIONS[name]
            if not lo<=len(args)<=hi or (name=="COUNTIFS" and len(args)%2) or (name in ("SUMIFS","AVERAGEIFS") and len(args)%2!=1):
                raise ValueError("Invalid spreadsheet function arity")
            node=("function",name,args)
        elif token.type=="OPERAND":
            if token.subtype=="RANGE":
                ref=reference(token.value,self.sheet,self.names)
                self.refs.append(ref)
                node=("ref",ref)
            elif token.subtype=="NUMBER":
                number=float(token.value)
                if not math.isfinite(number):raise ValueError("Invalid numeric formula literal")
                node=("literal",number)
            elif token.subtype=="TEXT":
                node=("literal",token.value[1:-1].replace('""','"'))
            elif token.subtype=="LOGICAL":
                node=("literal",token.value.upper()=="TRUE")
            elif token.subtype=="ERROR":
                if token.value!="#N/A":raise ValueError("Pre-existing spreadsheet error literal")
                node=("error","NA")
            else:raise ValueError("Unsupported arithmetic formula")
        else:raise ValueError("Invalid arithmetic formula")
        while self.peek():
            token=self.peek()
            if token.type=="OPERATOR-POSTFIX" and token.value=="%" and 60>=minimum:
                self.pop()
                node=("unary","%",node)
                continue
            if token.type!="OPERATOR-INFIX" or token.value not in PRECEDENCE:break
            precedence=PRECEDENCE[token.value]
            if precedence<minimum:break
            self.pop()
            node=("binary",token.value,node,self.expression(precedence+1,depth+1))
        return node

    def compile(self):
        node=self.expression()
        if self.peek():raise ValueError("Unsupported arithmetic formula")
        return node,self.refs


def compile_workbook(formulas_by_sheet):
    """Validate all formulas and static cross-sheet cycles before serialization."""
    names={name.casefold():name for name in formulas_by_sheet}
    plans={}; dependencies={}; budget=0
    for sheet,formulas in formulas_by_sheet.items():
        if (not isinstance(formulas,dict) or len(formulas)>MAX_FORMULAS_PER_SHEET
                or len(plans)+len(formulas)>MAX_FORMULAS_PER_WORKBOOK):raise ValueError("Invalid explicit formulas")
        for address,formula in formulas.items():
            if not isinstance(address,str) or not re.fullmatch(r"[A-Z]{1,2}[1-9][0-9]{0,2}",address):
                raise ValueError("Invalid local spreadsheet reference")
            key=(sheet,*coordinate(address))
            node,refs=Parser(formula,sheet,names).compile()
            budget+=sum(ref.size for ref in refs)
            if budget>MAX_DEPENDENCIES:raise ValueError("Formula dependency bound exceeded")
            plans[key]=node
            dependencies[key]=refs
    active=set(); done=set()
    def visit(key,depth=0):
        if key in active:raise ValueError("Circular spreadsheet formula")
        if key in done:return
        if depth>100:raise ValueError("Formula dependency depth exceeded")
        active.add(key)
        for ref in dependencies[key]:
            for dep in ref.keys():
                if dep in plans:visit(dep,depth+1)
        active.remove(key); done.add(key)
    for key in plans:visit(key)
    return plans


def scalar(value):
    if isinstance(value,RefValue):
        if len(value.rows)!=1 or len(value.rows[0])!=1:raise CalculationError()
        return value.rows[0][0]
    return value


def numeric(value):
    value=scalar(value)
    if value is None:return 0.0
    if type(value) is bool:return float(value)
    if isinstance(value,str):
        try:value=float(value.strip())
        except ValueError:raise CalculationError() from None
    if type(value) not in (int,float) or not math.isfinite(value):raise CalculationError()
    return float(value)


def finite(value):
    if type(value) not in (int,float) or not math.isfinite(value):raise CalculationError("NUM")
    return float(value)


def integer(value):
    return math.trunc(numeric(value))


def truth(value):
    value=scalar(value)
    if isinstance(value,str):
        if value.casefold() in ("true","false"):return value.casefold()=="true"
        raise CalculationError()
    return bool(numeric(value))


def text(value):
    value=scalar(value)
    if value is None:return ""
    if type(value) is bool:return "TRUE" if value else "FALSE"
    if type(value) in (float,int):
        return format(value,".15g")
    if isinstance(value,str):return value
    raise CalculationError()


def compare(a,b,op="="):
    a,b=scalar(a),scalar(b)
    if a is None:a="" if isinstance(b,str) else False if type(b) is bool else 0
    if b is None:b="" if isinstance(a,str) else False if type(a) is bool else 0
    def ordered(v):
        if type(v) is bool:return 2,v
        if isinstance(v,str):return 1,v.casefold()
        return 0,numeric(v)
    a,b=ordered(a),ordered(b)
    return {"=":lambda:a==b,"<>":lambda:a!=b,"<":lambda:a<b,"<=":lambda:a<=b,">":lambda:a>b,">=":lambda:a>=b}[op]()


def matrix(value):
    if not isinstance(value,RefValue):raise CalculationError()
    return value.rows


def flat(value):
    return value.flat() if isinstance(value,RefValue) else [value]


def numeric_arguments(args):
    result=[]
    for arg in args:
        if isinstance(arg,RefValue):
            result.extend(finite(v) for v in arg.flat() if type(v) in (int,float))
        else:
            result.append(numeric(arg))
    return result


def criterion(value,condition):
    condition=scalar(condition)
    if not isinstance(condition,str):return compare(value,condition)
    match=re.fullmatch(r"(<=|>=|<>|=|<|>)?(.*)",condition,re.S)
    op,operand=match.group(1) or "=",match.group(2)
    # Numeric criteria compare numeric cells, not arbitrary strings.
    try:number=float(operand)
    except ValueError:number=None
    if number is not None and math.isfinite(number):
        if value is None:value=0
        return type(value) in (int,float) and compare(value,number,op)
    if operand.casefold() in ("true","false"):
        return type(value) is bool and compare(value,operand.casefold()=="true",op)
    if op in ("=","<>") and any(ch in operand for ch in "*?~"):
        pieces=[]; i=0
        while i<len(operand):
            ch=operand[i]
            if ch=="~" and i+1<len(operand) and operand[i+1] in "*?~":
                i+=1
                pieces.append("["+operand[i]+"]" if operand[i] in "*?" else operand[i])
            elif ch=="[":pieces.append("[[]")
            elif ch=="]":pieces.append("[]]")
            else:pieces.append(ch)
            i+=1
        matched=isinstance(value,str) and fnmatchcase(value.casefold(),"".join(pieces).casefold())
        return matched if op=="=" else not matched
    if operand=="":
        matched=value is None or value==""
        if op in ("=","<>"):return matched if op=="=" else not matched
    return compare(value,operand,op)


def calc_function(name,args):
    if name=="SUMPRODUCT":
        grids=[matrix(arg) for arg in args]
        dims=(len(grids[0]),len(grids[0][0]))
        if any((len(g),len(g[0]))!=dims for g in grids):raise CalculationError()
        return finite(sum(math.prod(float(v) if type(v) in (int,float) else 0 for v in values) for values in zip(*(arg.flat() for arg in args))))
    if name=="COUNTBLANK":return sum(v is None or v=="" for v in flat(args[0]))
    if name in ("SUM","AVERAGE","MIN","MAX","COUNT","COUNTA","PRODUCT","SUMSQ","MEDIAN","STDEV.S","STDEV.P","VAR.S","VAR.P","NPV"):
        if name=="COUNTA":return sum(v is not None for a in args for v in flat(a))
        if name=="NPV":
            rate=numeric(args[0])
            values=numeric_arguments(args[1:])
            return finite(sum(v/(1+rate)**(i+1) for i,v in enumerate(values)))
        nums=numeric_arguments(args)
        if name=="SUM":return finite(sum(nums))
        if name=="COUNT":return len(nums)
        if name=="AVERAGE":
            if not nums:raise CalculationError("DIV0")
            return finite(sum(nums)/len(nums))
        if name=="MIN":return min(nums,default=0)
        if name=="MAX":return max(nums,default=0)
        if name=="PRODUCT":return finite(math.prod(nums)) if nums else 0
        if name in ("MEDIAN","STDEV.S","STDEV.P","VAR.S","VAR.P"):
            function={"MEDIAN":statistics.median,"STDEV.S":statistics.stdev,"STDEV.P":statistics.pstdev,"VAR.S":statistics.variance,"VAR.P":statistics.pvariance}[name]
            if len(nums)<(2 if name.endswith(".S") else 1):raise CalculationError("DIV0")
            return finite(function(nums))
        return finite(sum(v*v for v in nums))
    if name in ("AND","OR"):
        values=[truth(v) for arg in args for v in flat(arg) if not isinstance(arg,RefValue) or type(v) in (int,float,bool)]
        if not values:raise CalculationError()
        return all(values) if name=="AND" else any(values)
    if name=="NOT":return not truth(args[0])
    if name=="ISNUMBER":return type(scalar(args[0])) in (int,float)
    if name=="ISTEXT":return isinstance(scalar(args[0]),str)
    if name=="ISBLANK":return scalar(args[0]) is None
    if name in ("ROUND","ROUNDUP","ROUNDDOWN"):
        digits=integer(args[1])
        if not -15<=digits<=15:raise CalculationError("NUM")
        mode={"ROUND":ROUND_HALF_UP,"ROUNDUP":ROUND_UP,"ROUNDDOWN":ROUND_DOWN}[name]
        with localcontext() as context:
            context.prec=340
            return finite(float(Decimal(str(numeric(args[0]))).quantize(Decimal(1).scaleb(-digits),rounding=mode)))
    if name=="ABS":return abs(numeric(args[0]))
    if name=="INT":return math.floor(numeric(args[0]))
    if name=="SQRT":return finite(math.sqrt(numeric(args[0])))
    if name in ("CEILING","FLOOR"):
        value,step=map(numeric,args)
        if step<=0:raise CalculationError()
        return finite((math.ceil(value/step) if name=="CEILING" else math.floor(value/step))*step)
    if name=="MOD":return finite(numeric(args[0])%numeric(args[1]))
    if name=="POWER":return finite(numeric(args[0])**numeric(args[1]))
    if name in ("CONCAT","CONCATENATE"):
        result="".join(text(v) for a in args for v in flat(a))
        if len(result)>3000:raise CalculationError()
        return result
    if name=="LEN":return len(text(args[0]))
    if name=="TRIM":return re.sub(r" +"," ",text(args[0]).strip(" "))
    if name=="LOWER":return text(args[0]).lower()
    if name=="UPPER":return text(args[0]).upper()
    if name=="EXACT":return text(args[0])==text(args[1])
    if name in ("LEFT","RIGHT","MID"):
        value=text(args[0])
        if name=="MID":
            start,count=integer(args[1]),integer(args[2])
            if start<1 or count<0:raise CalculationError()
            return value[start-1:start-1+count]
        count=integer(args[1]) if len(args)>1 else 1
        if count<0:raise CalculationError()
        return value[:count] if name=="LEFT" else value[-count:] if count else ""
    if name in ("SUMIF","COUNTIF","AVERAGEIF","SUMIFS","COUNTIFS","AVERAGEIFS"):
        if name in ("SUMIF","COUNTIF","AVERAGEIF"):
            criteria=[(args[0],args[1])]
            target=args[2] if len(args)>2 else args[0]
        elif name=="COUNTIFS":
            criteria=list(zip(args[::2],args[1::2]));target=args[0]
        else:
            target=args[0];criteria=list(zip(args[1::2],args[2::2]))
        rows=matrix(target);dims=(len(rows),len(rows[0]))
        values=target.flat(); masks=[True]*len(values)
        for ref,cond in criteria:
            grid=matrix(ref)
            if (len(grid),len(grid[0]))!=dims:raise CalculationError()
            masks=[m and criterion(v,cond) for m,v in zip(masks,ref.flat())]
        if name.startswith("COUNT"):return sum(masks)
        nums=[finite(v) for m,v in zip(masks,values) if m and type(v) in (int,float)]
        if name.startswith("AVERAGE"):
            if not nums:raise CalculationError("DIV0")
            return finite(sum(nums)/len(nums))
        return finite(sum(nums))
    if name=="INDEX":
        rows=matrix(args[0]);r=integer(args[1]);c=integer(args[2]) if len(args)>2 else 1
        if not 1<=r<=len(rows) or not 1<=c<=len(rows[0]):raise CalculationError("REF")
        return rows[r-1][c-1]
    if name in ("MATCH","XLOOKUP"):
        keys=matrix(args[1])
        if len(keys)!=1 and len(keys[0])!=1:raise CalculationError()
        keys=args[1].flat()
        if name=="MATCH" and numeric(args[2])!=0:raise UnsupportedFormula("Approximate lookups are unsupported")
        if name=="XLOOKUP" and len(matrix(args[2]))!=len(matrix(args[1])):raise CalculationError()
        if name=="XLOOKUP" and (len(matrix(args[2])[0])!=len(matrix(args[1])[0]) or len(args[2].flat())!=len(keys)):raise CalculationError()
        for index,key in enumerate(keys):
            if compare(key,args[0]):
                return index+1 if name=="MATCH" else args[2].flat()[index]
        if name=="XLOOKUP" and len(args)==4:return scalar(args[3])
        raise CalculationError("NA")
    if name in ("VLOOKUP","HLOOKUP"):
        rows=matrix(args[1]);index=integer(args[2]);exact=not truth(args[3])
        if not exact:raise UnsupportedFormula("Approximate lookups are unsupported")
        if name=="VLOOKUP":
            if not 1<=index<=len(rows[0]):raise CalculationError("REF")
            for row in rows:
                if compare(row[0],args[0]):return row[index-1]
        else:
            if not 1<=index<=len(rows):raise CalculationError("REF")
            for col,key in enumerate(rows[0]):
                if compare(key,args[0]):return rows[index-1][col]
        raise CalculationError("NA")
    if name in ("PMT","PV","FV"):
        rate,nper,third=map(numeric,args[:3])
        fourth=numeric(args[3]) if len(args)>3 else 0
        timing=numeric(args[4]) if len(args)>4 else 0
        if timing not in (0,1) or nper<0 or rate<=-1:raise CalculationError("NUM")
        growth=(1+rate)**nper
        annuity=nper if rate==0 else (growth-1)/rate
        annuity*=1+rate*timing
        if name=="PMT":return finite(-(fourth+third*growth)/annuity)
        if name=="PV":return finite(-(fourth+third*annuity)/growth)
        return finite(-(fourth*growth+third*annuity))
    raise CalculationError()


def evaluate_workbook(book,expected_by_sheet,*,return_values=False):
    """Calculate every admitted formula and separately assert supplied values."""
    formulas={}
    for sheet in book.worksheets:
        formulas[sheet.title]={cell.coordinate:cell.value for row in sheet.iter_rows() for cell in row if cell.data_type=="f"}
    plans=compile_workbook(formulas)
    cache={}; remaining=MAX_OPERATIONS
    def tick(n=1):
        nonlocal remaining
        remaining-=n
        if remaining<0:raise ValueError("Formula calculation budget exceeded")
    def read(key):
        if key in cache:return cache[key]
        if key not in plans:
            tick()
            cell=book[key[0]]._cells.get(key[1:])
            return cell.value if cell is not None else None
        value=scalar(eval_node(plans[key]))
        if value is None:value=0
        if type(value) in (int,float):finite(value)
        elif not isinstance(value,(str,bool)):raise CalculationError()
        if isinstance(value,str) and len(value)>3000:raise CalculationError()
        cache[key]=value
        return value

    def eval_node(node):
        tick()
        try:
            kind=node[0]
            if kind=="literal":return node[1]
            if kind=="error":raise CalculationError(node[1])
            if kind=="ref":
                ref=node[1]
                tick(ref.size)
                return RefValue([[read((ref.sheet,r,c)) for c in range(ref.left,ref.right+1)] for r in range(ref.top,ref.bottom+1)])
            if kind=="unary":
                value=numeric(eval_node(node[2]))
                return finite(-value if node[1]=="-" else value/100 if node[1]=="%" else value)
            if kind=="binary":
                op=node[1];a,b=eval_node(node[2]),eval_node(node[3])
                if op in ("=","<>","<","<=",">",">="):return compare(a,b,op)
                if op=="&":
                    result=text(a)+text(b)
                    if len(result)>3000:raise CalculationError()
                    return result
                a,b=numeric(a),numeric(b)
                return finite({"+":lambda:a+b,"-":lambda:a-b,"*":lambda:a*b,"/":lambda:a/b,"^":lambda:a**b}[op]())
            name,args=node[1],node[2]
            if name=="IF":
                return eval_node(args[1]) if truth(eval_node(args[0])) else eval_node(args[2]) if len(args)>2 else False
            if name in ("IFERROR","IFNA"):
                try:return eval_node(args[0])
                except CalculationError as error:
                    if name=="IFNA" and error.code!="NA":raise
                    return eval_node(args[1])
            return calc_function(name,[eval_node(arg) for arg in args])
        except (ZeroDivisionError,OverflowError,ArithmeticError) as error:
            raise CalculationError("DIV0" if isinstance(error,ZeroDivisionError) else "NUM") from None
        except ValueError as error:
            if isinstance(error,(CalculationError,UnsupportedFormula)) or str(error)=="Formula calculation budget exceeded":raise
            raise CalculationError("NUM") from None

    for key in plans:read(key)
    for sheet,expected in expected_by_sheet.items():
        if not isinstance(expected,dict) or len(expected)>100:raise ValueError("Invalid expected formula values")
        for address,wanted in expected.items():
            if not isinstance(address,str) or not re.fullmatch(r"[A-Z]{1,2}[1-9][0-9]{0,2}",address):
                raise ValueError("Invalid expected formula values")
            key=(sheet,*coordinate(address))
            if key not in plans or type(wanted) not in (int,float) or not math.isfinite(wanted):
                raise ValueError("Invalid expected formula values")
            actual=cache[key]
            if type(actual) not in (int,float) or not math.isclose(actual,wanted,rel_tol=1e-10,abs_tol=1e-10):
                raise ValueError("Expected formula value mismatch")
    if return_values:
        # Private caller-only calculation results. Never emit these in telemetry.
        return dict(cache)
    return {sheet:sum(key[0]==sheet for key in cache) for sheet in formulas}
