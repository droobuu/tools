"""Basic tests for ctx.py. Run: py test_ctx.py"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ctx

SAMPLE_PY = '''
import os
from typing import List

X = 5
Y: int = 3


class Base:
    pass


class Foo(Base):
    """A foo."""

    @staticmethod
    def bar(x: int, y: str = "a") -> bool:
        return True

    def baz(self, *args, **kw):
        pass


def top(a, b=2) -> List[int]:
    return []
'''

SAMPLE_JS = '''import { a, b } from './lib';
import React from 'react';

export const NAME = 'app';

export default function App(props) {
  return <div>{props.title}</div>;
}

class Store {
  constructor(state) {
    this.state = state;
  }
  get items() {
    return this.state.items;
  }
  dispatch(action) {
    return action;
  }
}

const add = (x, y) => x + y;

function main() {
  // TODO: wire up events
  console.log(NAME);
}

export { Store, add, main };
'''

SAMPLE_CPP = '''#include <vector>
#include "utils.h"

class Widget {
public:
  Widget(int w, int h);
  void draw();
  int area() const { return w_ * h_; }
  int w_, h_;
};

void Widget::draw() {
  // TODO: use GPU
}
'''

SAMPLE_JAVA = '''package com.example;

import java.util.List;

public class Account {
    private String owner;
    private double balance;

    public Account(String owner) {
        this.owner = owner;
    }

    public void deposit(double amount) {
        if (amount > 0) {
            balance += amount;
        }
    }

    public double getBalance() {
        return balance;
    }
}
'''

SAMPLE_RUST = '''use std::collections::HashMap;

pub struct Point {
    pub x: f64,
    pub y: f64,
}

impl Point {
    pub fn new(x: f64, y: f64) -> Self {
        Point { x, y }
    }

    pub fn distance(&self, other: &Point) -> f64 {
        // TODO: optimize
        ((self.x - other.x).powi(2) + (self.y - other.y).powi(2)).sqrt()
    }
}

fn main() {
    let p = Point::new(1.0, 2.0);
}
'''

SAMPLE_GO = '''package main

import (
    "fmt"
    "math"
)

type User struct {
    Name string
    Age  int
}

func (u *User) Greet() string {
    return fmt.Sprintf("hi %s", u.Name)
}

func main() {
    u := &User{Name: "bob", Age: 30}
    fmt.Println(u.Greet())
    // TODO: add validation
}
'''


def test_python_analysis():
    info = ctx.analyze_python(SAMPLE_PY)
    assert "os" in info["imports"]
    assert "typing.{List}" in info["imports"]
    assert info["constants"]["X"] == "5"
    assert info["constants"]["Y"] == "3"
    foo = [c for c in info["classes"] if c["name"] == "Foo"][0]
    assert foo["bases"] == ["Base"]
    assert foo["doc"] == "A foo."
    bar = [m for m in foo["methods"] if m["name"] == "bar"][0]
    assert bar["sig"] == "def bar(x: int, y: str='a') -> bool"
    assert bar["kind"] == "staticmethod"
    baz = [m for m in foo["methods"] if m["name"] == "baz"][0]
    assert baz["sig"] == "def baz(self, *args, **kw)"
    top = info["functions"][0]
    assert top["sig"] == "def top(a, b=2) -> List[int]"


def test_generic_analysis():
    js = 'import { x } from "y";\nconst f = (a) => a;\nexport class C {}\n'
    info = ctx.analyze_generic(js)
    assert info["imports"] == ["y"]
    assert [f["name"] for f in info["functions"]] == ["f"]
    assert [c["name"] for c in info["classes"]] == ["C"]
    assert info["classes"][0]["methods"] == []


def test_js_methods():
    info = ctx.analyze_generic(SAMPLE_JS)
    assert info["imports"] == ["./lib", "react"]
    assert [f["name"] for f in info["functions"]] == ["App", "add", "main"]
    assert [c["name"] for c in info["classes"]] == ["Store"]
    store = info["classes"][0]
    assert [m["name"] for m in store["methods"]] == \
        ["constructor", "items", "dispatch"]
    assert len(info["todos"]) == 1
    assert info["todos"][0]["line"] == 25


def test_cpp_methods():
    info = ctx.analyze_generic(SAMPLE_CPP)
    assert info["imports"] == ["vector", "utils.h"]
    assert [c["name"] for c in info["classes"]] == ["Widget"]
    widget = info["classes"][0]
    assert [m["name"] for m in widget["methods"]] == \
        ["Widget", "draw", "area"]
    assert [f["name"] for f in info["functions"]] == []
    assert len(info["todos"]) == 1


def test_java_methods():
    info = ctx.analyze_generic(SAMPLE_JAVA)
    assert info["imports"] == ["java.util.List"]
    assert [c["name"] for c in info["classes"]] == ["Account"]
    account = info["classes"][0]
    assert [m["name"] for m in account["methods"]] == \
        ["Account", "deposit", "getBalance"]
    assert [f["name"] for f in info["functions"]] == []


def test_rust_analysis():
    info = ctx.analyze_generic(SAMPLE_RUST)
    assert info["imports"] == ["std::collections::HashMap"]
    assert [c["name"] for c in info["classes"]] == ["Point"]
    point = info["classes"][0]
    assert [m["name"] for m in point["methods"]] == ["new", "distance"]
    assert [f["name"] for f in info["functions"]] == ["main"]
    assert len(info["todos"]) == 1


def test_go_analysis():
    info = ctx.analyze_generic(SAMPLE_GO)
    assert info["imports"] == ["fmt", "math"]
    assert [c["name"] for c in info["classes"]] == ["User"]
    user = info["classes"][0]
    assert [m["name"] for m in user["methods"]] == ["Greet"]
    assert [f["name"] for f in info["functions"]] == ["main"]
    assert len(info["todos"]) == 1


def test_report_and_render():
    rep = ctx.build_report(os.path.dirname(os.path.abspath(__file__)))
    assert rep["file_count"] >= 1
    assert any(f["path"] == "ctx.py" for f in rep["files"])
    text = ctx.render_text(rep)
    assert "TREE" in text
    parsed = json.loads(json.dumps(rep))
    assert parsed["root"] == rep["root"]


if __name__ == "__main__":
    test_python_analysis()
    test_generic_analysis()
    test_js_methods()
    test_cpp_methods()
    test_java_methods()
    test_rust_analysis()
    test_go_analysis()
    test_report_and_render()
    print("all tests passed")
